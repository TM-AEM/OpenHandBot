# PROGRESS — OHB2-SOLID-R1-PR11-F1-F2-REMEDIATION (2026-12-23)

Verdict: `IMPLEMENTED_AND_VERIFIED_LOCALLY` — narrow remediation of the two
findings from the read-only pre-merge verification of PR #11
(`OHB2-SOLID-R1-PR11-PRE-MERGE-VERIFICATION`, verdict `CHANGES_REQUIRED`).
No commit, push, PR update, merge or deploy in this task, pending explicit
owner authorization; no independent review initiated (per workflow).

## Baseline (verified live before editing, 2026-12-23)

| Item | Value |
|---|---|
| PR #11 | `OPEN`, head branch `arena/44ddc4ce-openhandbot` |
| PR head SHA | `8648d1799e0cf3098192d4c6ddcef62d4c1297c7` (unchanged since creation 2026-12-22T20:52:04Z) |
| Base SHA | `97fbe764e6f912451e010dd165d65b4eaa97edf9` (`main`) |
| Session branch | `arena/94345f51-openhandbot` @ `97fbe76…`, no upstream, clean tree, no stashes |

Session-branch discrepancy, handled without switching branches: this session
is based on `main`, not on the PR branch, so the exact PR-head versions of the
seven PR files were materialized into the working tree byte-for-byte (every
Git blob hash matched the live PR Files API; pristine copies kept outside the
repo for delta computation). All remediation edits below are on top of those
exact versions; the remediation-only delta vs PR head `8648d17…` is the five
files listed under Changes. Publication to `arena/44ddc4ce-openhandbot` still
requires the owner-authorized steps at the end of this entry.

Findings reconfirmed on the exact PR versions before editing:
F1 — `invalidate_previous_response` declared a bare `db` parameter
(`bot/response_display.py:91-93` in the PR version) while the Phase 5 report
claimed both response-display consumers were typed.
F2 — the substitution tests never exercised a partial deletion failure, so the
`note_response_delete_error` call path had no double-based proof.

## Changes (remediation delta vs PR head 8648d17…)

- `bot/response_display.py` — F1: `invalidate_previous_response` now declares
  `db: ResponseDisplayStore`, matching `track_response_part`. Annotation only;
  argument order, keyword-only parameters, defaults and return behavior are
  unchanged (AST-verified). No `Database`, SQL, transaction or wiring change.
- `tests/test_database_ports.py` — F2: `FakeDisplayBot` gained an optional
  `delete_errors` mapping (raises the given exception for that message id,
  following the existing `BadRequest("Message can't be deleted")` convention
  from `test_response_display_invalidation.py`), and the new test
  `test_invalidate_partial_deletion_failure_is_noted_over_double` arranges
  previous parts `(11, 12)`, fails the deletion of 12, and asserts
  `generation == 3`, `bot.deleted == [(4242, 11)]` and
  `store.notes == [(4242, "failed=1/2")]` — the exact
  `f"failed={failed}/{len(old_ids)}"` format from the implementation. The
  notes assertion fails if `note_response_delete_error` is not called.
- `docs/reviews/OHB2-SOLID-R1-PHASE5-DATABASE-ISP01-REPORT.md` and
  `docs/reviews/OHB2-SOLID-R1-PHASE4-NOTIFIER-SRP03-AUDIT-REPORT.md` — added a
  short publication-status note under each verdict: the historical
  "no commit/push/PR" statements described the state when those reports were
  written (accurate then) and were superseded when the work was committed as
  `8648d17…` and published as PR #11. Historical findings unchanged.
- This entry — the same clarification for the Phase 4/5 entries below, whose
  bodies are preserved untouched as the historical record.

## Verification (external venv `/tmp/pr11-venv`, Python 3.11.2)

| Command | Result | Exit |
|---|---|---|
| `pytest -q tests/test_database_ports.py::test_invalidate_partial_deletion_failure_is_noted_over_double` | 1 passed in 0.23s | 0 |
| `pytest -q tests/test_database_ports.py` | 13 passed in 0.29s | 0 |
| Focused regression (ports + response-display invalidation + single-active-control + control-remediation) | 92 passed in 7.23s | 0 |
| `pytest -q` (full suite) | 3714 passed (= 3713 + 1 new), 60 subtests, in 222.39s | 0 |
| `pyflakes bot/ automation/ tools/ main.py tests/` | clean | 0 |
| `py_compile` on changed Python files | clean | 0 |
| `tools/check_quality_gates.py` | OK (G1–G7) | 0 |
| `git diff --check` | clean | 0 |
| `pytest -q tests/test_doc_code_parity.py` | 16 passed | 0 |
| AST probe | both `invalidate_previous_response` and `track_response_part` annotate `db: ResponseDisplayStore`; order/defaults/returns preserved | 0 |
| Inheritance probe | `FakeResponseDisplayStore`/`FakeControlStore` bases are `(object,)`, not `Database` subclasses | 0 |

Notion: updated the OpenHandBot tracker page «قائمة» (`420024c0-325a-8151-bf27-e45109e203c6`)
with this task's scope, status, exact results and publication state at
2026-12-23T14:06Z; the txtme page was not touched. Independent review: not
initiated (per workflow: one comprehensive review, not started here).

## Publication status and proposed next steps (owner authorization required)

- PR #11 is unchanged: still `OPEN` at head `8648d17…`; its CI evidence
  belongs to that head, not to this remediation. This remediation must not be
  described as merge-ready until it is published and CI passes on the new
  exact head SHA.
- Proposed publication: apply the five-file remediation delta above onto
  `arena/44ddc4ce-openhandbot`, commit (suggested message:
  `fix(ohb2): type invalidate db parameter and cover partial deletion (PR11 F1/F2)`),
  push that branch, and wait for CI on the new head. The PR description was
  not modified in this task; suggested body correction (for the owner): the
  Phase 5 bullet "Consumers typed against the ports (annotations only)" is
  now accurate for `invalidate_previous_response` as well once this delta is
  published, and the verification line should gain the F1/F2 remediation.
- Nothing was committed or pushed from this session.

---

# PROGRESS — OHB2-SOLID-R1-PHASE5-DATABASE-ISP01-ARENA (2026-12-22)

Verdict: `IMPLEMENTED_AND_VERIFIED_LOCALLY` — smallest justified ISP slice:
two new narrow ports, annotation-only; evidence + consumer matrix in
`docs/reviews/OHB2-SOLID-R1-PHASE5-DATABASE-ISP01-REPORT.md`.
No transaction, schema, SQL or wiring change; no commit/push/PR/merge/deploy
(per task §2); no independent review initiated. Phase 4's uncommitted
entries/report preserved untouched below.

## Baseline

| Item | Value |
|---|---|
| Task ID | `OHB2-SOLID-R1-PHASE5-DATABASE-ISP01-ARENA` |
| `origin/main` (fetched this session) | `97fbe764e6f912451e010dd165d65b4eaa97edf9`, tree `e083c7329d71318ef4630d4dbb6a7d8cc3f58bc8` |
| CI on `main` | run `51028889405` success (Python 3.11, 3.13, frontend) |
| Session branch / HEAD | `arena/44ddc4ce-openhandbot` @ `e60f18a…` |

## What changed (working tree only, uncommitted)

- New `bot/database_ports.py`: `ControlMessageStore` (7 ops, exclusively used
  by `ControlMessageLifecycle`) and `ResponseDisplayStore` (3 ops, exclusively
  used by `bot/response_display.py`), signatures mirrored verbatim from
  `Database` and pinned by tests.
- `bot/control_message.py` / `bot/response_display.py`: consumer parameters
  typed against the ports (annotations only; `Database` satisfies both
  structurally, wiring unchanged).
- New `tests/test_database_ports.py`: signature equality vs `Database`,
  structural `isinstance`, and in-memory doubles driving both consumers
  (control happy / uncertain fail-closed / persist-failure rollback;
  response-display current/stale generation, duplicate-update no-op,
  previous-parts deletion).

Deferred/rejected with evidence (full matrix in the report): Notifier (28,
Phase 4), outbox aggregate (~33 across helpers), handlers (49, DIP-01),
polling (11 + `CLAIM_*` constants), refresh union (15), deletion (9 +
`REMOTE_*` constants + shared `is_deleted`), generic settings (2),
composition root (concrete by design). `Database` remains sole owner of the
connection and all transactions.

## Verification (external venv, Python 3.11.2)

- New ports tests: 12 passed. Control/response/attachment-r1-r3 regression: 129 passed. Notifier group: 90 passed.
- Full suite `--cov=bot --cov=main`: 3713 passed (= 3701 + 12 new), 60 subtests; coverage 10154/11348 = 89.48%.
- `pyflakes`, `bandit -lll -s B613`, `pip_audit`, `check_quality_gates.py`, `git diff --check`, `py_compile` changed modules: all exit 0.
- Not run locally: Python 3.13 (CI covers it); no live services invoked.

---

# PROGRESS — OHB2-SOLID-R1-PHASE4-NOTIFIER-SRP03-ARENA (2026-12-22)

Verdict: `NO_REFACTOR_JUSTIFIED` — audit evidence in
`docs/reviews/OHB2-SOLID-R1-PHASE4-NOTIFIER-SRP03-AUDIT-REPORT.md`.
No production code, test, schema or wiring change; no commit/push/PR/merge/deploy
(per task §2); no independent review initiated.

## Baseline

| Item | Value |
|---|---|
| Task ID | `OHB2-SOLID-R1-PHASE4-NOTIFIER-SRP03-ARENA` |
| `origin/main` (fetched this session) | `97fbe764e6f912451e010dd165d65b4eaa97edf9`, tree `e083c7329d71318ef4630d4dbb6a7d8cc3f58bc8` |
| CI on `main` | run `51028889405` success (Python 3.11, 3.13, frontend) |
| Session branch / HEAD | `arena/44ddc4ce-openhandbot` @ `e60f18a…` (diff vs `main`: this file only, from earlier tasks) |
| Working tree before | clean; no stashes; no untracked files; `.openhands/` absent |

## Decision summary

Notifier's sub-responsibilities already sit behind invocable seams (pure compose
functions, `_fetch_all`, `_final_reply`/`_deliver_display`, recovery method pair,
`tick()`), persistence is fully delegated to `Database` (28 operations, no SQL in
`notifier.py`), and the remaining interleaving is the documented single-owner state
machine (event-first, write-ahead pending marker, no-`await` reconcile-to-snapshot
window, single `set_notifier_pending` writer — both pinned by tests). Each candidate
extraction (store protocol, policy, delivery executor, recovery, loop) was evaluated
and rejected with trace evidence in the Phase 4 report. Revisit only on a second
transport/consumer, multi-writer deployment, or a test inexpressible through current
seams.

## Verification (external venv, Python 3.11.2)

- Notifier-focused group: 132 passed. Related regression group: 136 passed.
- Full suite `--cov=bot --cov=main`: 3701 passed, 60 subtests; coverage 10136/11330 = 89.46% (unchanged).
- `pyflakes`, `bandit -lll -s B613`, `pip_audit`, `check_quality_gates.py`, `git diff --check`, `py_compile bot/notifier.py`: all exit 0.
- Not run locally: Python 3.13 (CI covers it), live Telegram/OpenHands (never invoked).

Files changed by this task (working tree only, uncommitted): this entry + the Phase 4
report above. Notion `قائمة` updated with the Phase 4 findings; txtme untouched.

---

# PROGRESS — OHB2-SOLID-R1-PHASE3-PUBLISH-ARENA (2026-12-22)

Verdict: `BLOCKED` — Phase 3 was already published before this session; no new commit or PR was created.

## Verified baseline (independently fetched)

| Item | Value |
|---|---|
| `origin/main` | `97fbe764e6f912451e010dd165d65b4eaa97edf9`, tree `e083c7329d71318ef4630d4dbb6a7d8cc3f58bc8` (matches the task's reported synchronized baseline) |
| Published branch | `origin/arena/1f3c4d07-openhandbot` = `80562e4a3cb533eda19415e0b28ae9958a92f32f` |
| PR | #10 `MERGED` 2026-12-22T10:01:44Z, merge commit `97fbe76…`, parents `bb4ee26…` + `80562e4…`, 5 files, +427/-3 |
| Merge tree vs Phase 3 commit tree | identical (`e083c732…`); `git diff 80562e4 97fbe76` is empty |
| Session branch (this session) | `arena/44ddc4ce-openhandbot` @ `9f72ba0` — cannot switch to the previous session branch |

## Phase 3 recovery evidence

Exact blobs in `80562e4`, in `origin/main`, and in the current worktree match the reported
prefixes: `bot/attachment_store.py` `2d5cdfbb…`, `bot/outbox.py` `01d67c4f…`,
`tests/test_attachment_store_r3.py` `478b5fc5…`. The five Phase 3 files are all present.
Nothing was recreated, overwritten, staged for publication, pushed to `main`, merged or deployed
in this session. The only local diff vs `main` on this session branch remains the earlier
environment-setup entry in this file.

## Reproduced verification (external venv, Python 3.11.2)

- `tests/test_attachment_store_r3.py`: 19 passed; two-connection test repeated 30×, 0 failures.
- Related attachment/outbox/agent-file/reaper/lifecycle/thread-affinity/manifest group: 1039 passed
  (selection reconstructed to the reported count; the report preserved no exact file list).
- Full suite `--cov=bot --cov=main`: 3701 passed, 60 subtests; coverage 10136/11330 = 89.46%.
- `pyflakes`, `bandit -lll -s B613`, `pip_audit`, `tools/check_quality_gates.py`, `git diff --check`: all exit 0.
- GitHub CI: PR run `51028112614` success (3.11, 3.13, frontend); `main` run `51028889405` success (same three jobs).

## Blocker and next step

Creating the requested PR from this session branch would contain only the unrelated
environment-setup entry, and from the old branch it would be empty/already merged — both violate
the exact five-file Phase 3 scope. Owner confirmation is needed to close this publish task as
already-published via PR #10. Independent review was not initiated (per the agreed workflow).

Notion: appended a `BLOCKED: already published via PR #10` note at the top of the `قائمة` page.

---

# PROGRESS — REPO-IMPORT-AND-ENV-SETUP (2026-12-22)

## Baseline and acceptance criteria

| Field | Value |
|---|---|
| Task | استيراد المستودع وتجهيز البيئة (TM-AEM/OpenHandBot) |
| Branch / HEAD | `arena/44ddc4ce-openhandbot` / `97fbe764e6f912451e010dd165d65b4eaa97edf9` (Merge PR #10) |
| Remote | `https://github.com/TM-AEM/OpenHandBot.git` |
| Baseline working tree | clean قبل أي تغيير |

Acceptance criteria:

1. المستودع موجود على الفرع الحالي عند `97fbe76` بشجرة نظيفة.
2. بيئة Python: `.venv` (Python 3.11.2) مع `requirements-dev.txt` المثبّتة بنجاح.
3. بيئة Node: `npm ci` ناجح، و`npm run build` + `npm run lint` ناجحان.
4. ملف `.env` منشأ من `.env.example` (بدون أسرار حقيقية، ومُستثنى من Git) — التشغيل الفعلي للبوت يظل رهينًا بملء القيم الحقيقية من المالك.
5. خط الأساس موثّق بصدق: الفحوص الثابتة والأمنية والاختبارات، مع تسجيل أي فشل سابق/بيئي دون إخفائه وبدون تعديل كود أو اختبارات.

Out of scope: تشغيل البوت فعليًا (يحتاج أسرار حقيقية)، أي تعديل كود، أي نشر.

## Setup performed

- `python3 -m venv .venv` ثم `.venv/bin/pip install -r requirements-dev.txt` — نجاح (يشمل `requirements.txt`).
- `cp .env.example .env` — ملف مُستثنى من Git (`.gitignore: .env*`)، وكل قيمه فارغة كما في المثال.
- `npm ci --no-audit --no-fund` — نجاح، 178 حزمة (Node v22.22.3، npm 10.9.8؛ الحزمة المعلنة `npm@12.2.2` لم تُفرض).

## Verification (evidence)

| Check | Result |
|---|---|
| `pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| `tools/check_quality_gates.py` | OK (G1–G7 PASS) |
| `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | exit 0 |
| `pip_audit -r requirements-dev.txt` | `No known vulnerabilities found`, exit 0 |
| `npm run build` | exit 0 (vite build ناجح؛ تحذير صيغة config فقط) |
| `npm run lint` (`tsc --noEmit`) | exit 0 |
| `pytest -q` (`.venv` داخل المستودع) | **1 failed, 3700 passed, 60 subtests passed** في 254.19s |
| نفس الاختبار الفاشل مع venv خارجي (`/tmp/ohb-ext-venv`) | **1 passed** في 0.59s |

### سبب الفشل الوحيد (بيئي، مُتحقق منه وليس انحدار كود)

`tests/test_deploy_manifest.py:184` (`test_documented_manifest_is_import_sufficient`) يفرض
`not TELEGRAM.__file__.is_relative_to(ROOT)`. مع `.venv` داخل جذر المستودع تقع حزمة
`telegram` تحت `ROOT/.venv/...` فيفشل الشرط شكليًا؛ ومع venv خارج المستودع (كما في CI)
ينجح الاختبار. لم يُعدَّل أي كود أو اختبار لهذا السبب؛ البيئة القياسية الموثّقة في README
هي `.venv` داخل المستودع.

## Status

- Status: DONE (LOCAL) للاستيراد وتجهيز البيئة. تشغيل البوت نفسه: BLOCKED على أسرار حقيقية (`TELEGRAM_BOT_TOKEN`، `OPENHANDS_API_KEY`، `ALLOWED_TELEGRAM_ID`) يملؤها المالك في `.env`.
- Independent review: لم يُطلب / INDEPENDENT_REVIEW_BLOCKED (لا مراجع مستقل منفصل في هذه الجلسة).
- No code, test, schema, CI or dependency changes.

---

# PROGRESS — OHB2-SOLID-R1-PHASE3-ARCHITECTURE-AUDIT-AND-IMPLEMENTATION (2026-12-22)

Baseline `bb4ee26ff8aaf4f06c996fd64853f61e0a46530c`. Acceptance criteria, design and evidence:
`docs/reviews/OHB2-SOLID-R1-PHASE3-ARCHITECTURE-AUDIT-AND-IMPLEMENTATION-REPORT.md`.
Scope: delivery read protocols plus tests; no transaction, schema or behaviour change.
State: verified locally; committed on the session branch; not on GitHub `main`.

---

# PROGRESS — OHB2-D-R05-DOCUMENTATION-CORRECTION-AFTER-FRESH-REVIEW (2026-12-21)

## Baseline and acceptance criteria

| Field | Value |
|---|---|
| Task ID | `OHB2-D-R05-DOCUMENTATION-CORRECTION-AFTER-FRESH-REVIEW` |
| Branch / HEAD | `main` / `dfd11404d2c29243a6f3d5fa8b3ce20b7c0b8ee5` |
| Tree | `9286c2ef8d43d58cc30107a30ebfef47a2199434` |
| Target commit ancestor | Yes |
| Baseline working tree | clean |
| Scope | documentation-only corrections for R05-1, R05-2, R05-3 |

Acceptance criteria:

1. Targeted report states all three bounded waits use `_wait_with_diagnostics`, with accurate
   helper/diagnostic/cleanup wording and no stale raw-`TimeoutError` limitation.
2. Coverage evidence separates Python 3.11 and 3.13 baselines, labels the independent 3.11.18
   replay correctly, records failed Actions run `50824848378`, and does not invent a 3.13 value.
3. Session wording records `f465ed9` as the first containing commit for the full audit report
   and `7c4f798` as a subsequent amendment.
4. Documentation checks pass; no production code, tests, schema, CI, or coverage configuration
   changes; no commit or push.

## Corrections applied

- R05-1: replaced the stale R-03 raw-`TimeoutError` residual-risk text with the current
  `_wait_with_diagnostics` behavior and its test-only limitation.
- R05-2: separated Python 3.11 baseline `8292/9321` (8896 bp) and Python 3.13 baseline
  `8307/9321` (8912 bp); recorded independent Python 3.11.18 replay `9992/11290` (88.503%,
  8850 bp), explicitly not the exact Actions log; recorded Actions run `50824848378` as
  failed; recorded 3.13 as cancelled with current coverage unavailable.
- R05-3: verified `f465ed9` first added the full audit report and `7c4f798` amended it;
  corrected the session-versus-containing-commit wording in both affected documents.

## Verification

- `git diff --check`: exit 0.
- Documentation parity: 16 passed.
- Quality gates: OK.
- Git history: `f465ed9` is the first commit containing the full audit report; `7c4f798`
  and later commits amended it.
- No full test suite rerun (documentation-only task).
- Notion: `NOT UPDATED` — no supported connection available.

---

# PROGRESS — OHB2-7C4F798-REVIEW-FINDINGS-TARGETED-REMEDIATION (2026-12-21)

## Stage 1 — Baseline and acceptance criteria

| Field | Value |
|---|---|
| Task ID | `OHB2-7C4F798-REVIEW-FINDINGS-TARGETED-REMEDIATION` |
| Branch / HEAD | `main` / `b7c052bf67f90e5f828161c0b6e340026752b62b` |
| Target commit contained | `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d` (ancestor) |
| Baseline working tree | clean |
| In scope | F-01 timeout diagnostics, F-02 explicit completion dispatch, F-03 session-vs-commit wording, F-04 exhausted-lease renewal test |
| Out of scope | F-05 exactly-once delivery, schema migration, CI thresholds, commit/push, independent review, owner acceptance |

### Acceptance criteria

1. Both task waits in the concurrent completion test raise actionable `AssertionError`
   diagnostics containing task state and `send_calls`; a regression test proves it.
2. `CompletionWorker` explicitly dispatches outbox and creation; unknown kinds raise a
   fail-closed error and never call creation handling.
3. Documentation distinguishes remediation-session activity from the commit containing the
   report, without changing historical facts.
4. A test proves renewal is rejected for an exhausted row with a matching unexpired lease,
   and fails if `AND exhausted=0` is removed.
5. Focused/related tests, py_compile, quality gates, and `git diff --check` pass; no commit/push.

## Stage 2 — Targeted changes

- `tests/test_fresh_audit_remediation.py`: added `_wait_with_diagnostics`; both task waits and
  the pre-send wait now report task state and `send_calls`; added a diagnostic regression test.
- `bot/outbox.py`: explicit `outbox`/`creation` dispatch; unknown `ref_kind` raises
  `UnsupportedCompletionKindError` instead of falling through to creation.
- `tests/test_fresh_audit_remediation.py`: added unknown-kind fail-closed coverage and the
  exhausted-row/unexpired-lease renewal regression.
- R-05 reports: added session-vs-containing-commit wording. No DB CHECK migration was added.

## Stage 3 — Verification

| Check | Result |
|---|---|
| Focused file | 15 passed, exit 0 |
| Related completion/outbox suite (9 files) | 211 passed, exit 0 |
| Full suite | 3640 passed, 60 subtests passed, exit 0 |
| `py_compile` (affected files) | exit 0 |
| `pyflakes` (affected files) | exit 0 |
| Bandit high severity (affected file) | exit 0 |
| Doc parity | 16 passed, exit 0 |
| Quality gates | OK, exit 0 |
| `git diff --check` | exit 0 |
| Coverage evidence | Independent Python 3.11.18 replay: 9992/11290 (88.503%, 8850 bp), not an exact Actions log. Actions run 50824848378 failed; 3.11 job log: 9994/11290 (8852 bp). 3.13 job cancelled; current 3.13 coverage unavailable. |

Mutation checks in disposable copies: F-01 raw `TimeoutError` failed the diagnostic test;
F-02 creation fall-through failed the unknown-kind test; F-04 removing `AND exhausted=0`
failed the exhausted-lease test.

## Stage 4 — Status and limits

- Local implementation: `DONE (LOCAL)` for F-01..F-04; F-05 remains an architectural
  limitation and is not claimed fixed.
- Coverage ratchet: **FAIL** in GitHub Actions run `50824848378`; test execution passed,
  but the ratchet did not. Baselines: Python 3.11 `8292/9321` (8896 bp); Python 3.13
  `8307/9321` (8912 bp). Independent Python 3.11.18 replay: `9992/11290` (88.503%, 8850 bp),
  explicitly not the exact Actions log. The 3.11 job log records `9994/11290` (8852 bp);
  the 3.13 job was cancelled, so its current coverage result is unavailable. No threshold,
  baseline, or CI change was made.
- Notion: **NOT UPDATED** (no token/client available).
- No commit, push, merge, PR, deployment, or tag.
- Owner acceptance, independent-review PASS, and project closure are not granted.

---

# PROGRESS — OHB2-7C4F798-R05-DOCUMENTATION-CORRECTION-AND-REVIEW-HANDOFF (2026-12-21)

## Stage 1 — Baseline and scope

| Field | Value |
|---|---|
| Task ID | `OHB2-7C4F798-R05-DOCUMENTATION-CORRECTION-AND-REVIEW-HANDOFF` |
| Type | documentation correction and review handoff only |
| Branch / HEAD | `main` / `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d` |
| Parent | `f465ed9d3f0b70089231b78a33306f0eb001a8e6` |
| Baseline working tree | 3 modified documentation files + 1 untracked readiness report; no source/test changes |
| Stash | `stash@{0}` preserved |
| In scope | R-05 chronology, review-status accuracy, residual-risk visibility, external handoff |
| Out of scope | application behavior, tests, dependencies, independent review, owner acceptance, closure |

## Stage 2 — Evidence-backed chronology

1. **Historical snapshot and findings:** `f465ed9` is the historical baseline
   (`2026-12-21T01:27:42Z`, tree `74088ad072f7a6d69c8e28db7c0e1d53869f00c3`). The
   R-01/R-02/R-03 findings and historical mutation evidence are recorded in the targeted
   remediation report; they are not the later `7c4f798` review.
2. **Remediation:** `7c4f798` is the remediation target commit
   (`2026-12-21T02:43:37Z`, tree `6e5e359e8e9e614e6462957a082ba25e7b5dc4f2`).
3. **Blocked independent-review attempt:** the attempt for `7c4f798` was blocked before
   source inspection. It produced no review session, findings, or commit.
4. **Subsequent review of `7c4f798`:** performed against a disposable archive copy of the
   target commit. It inspected R-01/R-02/R-03/R-05 and reran focused/related/full tests,
   static checks, and mutations.
5. **Independence limitation:** same runtime, UID, and host as the implementation session;
   no independently controlled identity, VM, or container. The verdict is
   `INDEPENDENT_REVIEW_PARTIAL`, not `INDEPENDENT_REVIEW_PASS`.
6. **Acceptance status:** owner acceptance has not been granted; project closure has not
   been granted.

## Stage 3 — Corrections

- Clarified that `f465ed9` is the parent/historical baseline and `7c4f798` is the
  remediation target.
- Distinguished historical mutation evidence from the later `7c4f798` review.
- Preserved `INDEPENDENT_REVIEW_PARTIAL`; no independent PASS is claimed.
- Recorded R-01/R-02/R-03 as locally accepted and R-05 as failed in the target commit.
- Added residual risks: slow/stalled-send duplicate window, B-03 test-name overstatement,
  and unestablished multi-process concurrency. The historical R-03 raw-`TimeoutError` note
  was later corrected in `dfd1140`; all three relevant waits now use
  `_wait_with_diagnostics`.
- Rewrote the external handoff to state target tree, parent, scope, evidence, open findings,
  independence limits, required evidence, and prohibited claims.
- Notion: **NOT UPDATED — NOTION_UNAVAILABLE**.

## Stage 4 — Status

- Local implementation: R-01/R-02/R-03 locally verified; R-05 documentation corrected in
  the working tree only.
- Independent review: `INDEPENDENT_REVIEW_PARTIAL`.
- Owner acceptance: **NOT GRANTED**.
- Project closure: **NOT GRANTED**.
- No commit, push, merge, PR, deployment, CI, or production call.

---

# PROGRESS — OHB2-7C4F798-FINAL-DEFECT-VERIFICATION-AND-REPAIR (2026-12-21)

> Historical task record. Current status and verdict are in the top
> `OHB2-7C4F798-R05-DOCUMENTATION-CORRECTION-AND-REVIEW-HANDOFF` section. The historical
> `INDEPENDENT_REVIEW_BLOCKED` line below is not the current review verdict.

## Stage 1 — Task intake and baseline

| Field | Value |
|---|---|
| Task ID | `OHB2-7C4F798-FINAL-DEFECT-VERIFICATION-AND-REPAIR` |
| Type | defect re-verification and targeted documentation repair |
| Baseline | `main` at `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d`, parent `f465ed9` |
| Working tree before edits | no staged/modified/deleted files; one unrelated untracked readiness report from the prior blocked handoff task; existing stash preserved |
| In scope | R-01/R-02/R-03/R-05 source/test/documentation verification; disposable-copy mutations; progress and report corrections |
| Out of scope | independent review, owner acceptance, publication, CI, deployment, commits/pushes |

### Findings

- R-01: `renew_completion_claim` retains `AND next_attempt_at > ?` and `exhausted=0`; the
  committed regression test exercises an expired caller-owned lease and the exact boundary.
- R-02: `_complete_creation` has a `completion_claim_is_current` guard before the Telegram
  send, with no await between the guard and `safe_send_checked`; current, expired,
  superseded, vanished, and unclaimed paths are covered.
- R-03: the concurrency test uses bounded `asyncio.wait_for` waits, an explicit diagnostic
  assertion, and `finally` cleanup. It no longer depends on the 60-second pytest timeout.
- R-05: no code defect found; the historical report's wording still implied a review
  session even though the independent-review attempt was blocked before source inspection.
  Corrected additively without rewriting historical results.

## Stage 2 — Verification evidence

| Class | Command | Result |
|---|---|---|
| E3 | `pytest -q tests/test_fresh_audit_remediation.py` | 12 passed, exit 0 |
| E3 | related completion/outbox suite (9 files) | 208 passed, exit 0 |
| E4 | `pytest -q` (one complete invocation) | 3637 passed, 60 subtests passed, exit 0 |
| E1 | `compileall`, `pyflakes`, `bandit -lll`, `check_quality_gates.py`, `git diff --check` | all exit 0 |
| E3 | `tests/test_doc_code_parity.py` | 16 passed, exit 0 |

## Stage 3 — Mutation evidence (disposable copies only)

- R-01: removed `AND next_attempt_at > ?` and its binding; focused test failed with
  `AssertionError: assert True is False`, exit 1.
- R-02: removed the pre-send ownership guard; expired and superseded tests both failed
  because `send_calls` contained an unauthorized delivery, exit 1.
- R-03: disabled the creation claim block; concurrency test failed with
  `AssertionError: creation completion did not claim the row before sending
  (first_done=True, send_calls=[])`, exit 1, about 2.5s (bounded, not pytest-timeout).

## Stage 4 — Delivery status

- Status: `DONE (LOCAL)` for defect verification and documentation correction.
- No code or test change was required; the three known code/test findings were already
  correct and mutation-sensitive.
- No commit, push, merge, PR, deployment, CI trigger, or production API call.
- Independent review and owner acceptance remain pending. Notion is unavailable in this
  runtime; no update was claimed.

---

# PROGRESS — OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION (2026-12-21)

## Stage 1 — Task intake and requirements contract
| Field | Value |
|---|---|
| Task ID | `OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION` |
| Type | defect remediation (narrow, review findings R-01/R-02/R-03/R-05) |
| Objective | Add the missing renewal-expiry regression test, fence the creation send with a current-claim check, make the concurrent creation test fail by assertion instead of timeout, and correct the delivery record in the previous report. |
| In scope | `bot/outbox.py` (pre-send guard), `tests/test_fresh_audit_remediation.py`, `docs/reviews/OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION.md` (wording), this file, the new remediation report. |
| Out of scope | Re-implementing F-02/F-03/F-05, schema or migration changes, CI, deploy, commit/push, independent review, owner acceptance. |

### Acceptance criteria
| # | Criterion | Evidence class |
|---|---|---|
| 1 | A regression test fails when `AND next_attempt_at > ?` is removed from `renew_completion_claim`, and passes otherwise. | E3 + mutation |
| 2 | `_complete_creation` refuses to send under an expired, superseded, or missing claim, and still sends under a current claim and for unclaimed callers. | E3 + mutation |
| 3 | The concurrent creation test fails with a diagnostic assertion (not a timeout) when the claim is removed. | E3 + mutation |
| 4 | Previous report distinguishes snapshot commit, remediation-session commit, and review-session commit. | E0 |
| 5 | Full suite, compileall, pyflakes, bandit, `git diff --check`, quality gates pass. | E1 + E4 |

### Baseline Git state (before edits)
- Branch `main`, HEAD `f465ed9d3f0b70089231b78a33306f0eb001a8e6` (2026-12-21 01:27:42 +0000), equals `origin/main` and the reviewed snapshot.
- Working tree clean: staged 0 / modified 0 / untracked 0 / deleted 0 / ignored 0; `git diff --shortstat` empty.

## Stage 2-5 — Change, tests, verification
See `docs/reviews/OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION.md` for the full evidence matrix, mutation results, and remaining limits.

---

# PROGRESS — OHB2-FILE-SENDING-RISK-ACCEPTED-IMPLEMENTATION (2026-12-11)

## Stage 1 — Task intake and requirements contract
| Field | Value |
|---|---|
| Task ID | `OHB2-FILE-SENDING-RISK-ACCEPTED-IMPLEMENTATION` |
| Type | feature + integration (attachments → outbox → Agent Server) |
| Requested by | owner (risk-accepted continuation) |
| Objective | Deliver the accepted remote attachment path: safe local read, Agent Server discovery/upload, outbox ownership/trigger, caption and following-text dispatch, opt-in flag, and verified tests. |
| In scope | `bot/agent_files.py`, `StagingStore.read`, `outbox.attachment_batch_id`, DB migration/trigger, handler caption/text path, config flag, docs, tests. |
| Out of scope | PR/merge/push, production calls, dependency changes, host-suffix policy not requested in this task, owner acceptance, live E2E. |

### Owner authorization
| Action | Authorized? | Reference |
|---|---|---|
| Local edits | yes | current task |
| Git commit / push | no | not requested |
| PR / merge | no | not requested |
| Remote CI | no | not requested |
| Dependency install | no | not needed |
| Publication / deploy | no | not requested |

### Baseline Git state (captured before final verification)
- Repo: `/workspace/project/OpenHandBot`; branch: `main`; HEAD: `38123d44d45558d34496a673f40acb98f9f01b1c`.
- Tree: `92626d43b6bf3d9b127e0a2ae02edc92eb75b93d`; `HEAD@{0}`: `38123d44d45558d34496a673f40acb98f9f01b1c`.
- Working tree: 10 modified + 2 untracked; `git diff --shortstat` = 10 files changed, 401 insertions(+), 23 deletions(-).
- No pre-existing user changes were reverted or staged.

### Acceptance criteria
| # | Criterion | Evidence class |
|---|---|---|
| 1 | Agent Server URL is discovered only from the target conversation metadata, HTTPS/public-FQDN validated; no Cloud `Authorization` header is sent; exact bytes and `file_size` are checked; redirects fail closed. | E3 |
| 2 | Staging bytes are read only by opaque token, regular file, no symlink, exact size, under the 3 MiB bound. | E3 |
| 3 | One outbox row owns one batch atomically; duplicate ownership is rejected; a DB trigger mirrors sent/unknown/failed to delivered/uncertain/failed. | E3 + E4 |
| 4 | A stored caption or following text creates one outbox row whose persisted prompt contains the remote paths; the caption's already-processed update id is not reused. | E3 |
| 5 | Disabled remote delivery fails closed with no upload and a user-visible failure. | E3 |
| 6 | Full test suite, pyflakes, compile, bandit, pip-audit and `check_quality_gates.py` pass. | E1 + E3 + E4 |

## Stage 2 — Design and impact map
- Chosen approach: reuse the existing outbox as the only delivery mechanism. The batch CAS (`pending`/`intent_recorded` → `dispatching`) happens in the same `BEGIN IMMEDIATE` transaction that inserts the outbox row; the trigger is the only status mirror.
- Rejected alternatives: separate sender process (violates one-owner architecture), direct Telegram→Agent Server send outside outbox (loses retry/idempotency), trusting Telegram-supplied URL (SSRF/origin risk).
- Impact: `bot/db.py` (schema, migration, CAS, trigger, parsing), `bot/outbox.py` (pre-POST upload), `bot/handlers.py` (caption/text and path prompt), `bot/agent_files.py` (new isolated client), `bot/attachments.py` (bounded read), `bot/app.py`/`bot/config.py` (wiring/flag), docs/tests.
- Risk tier: High for schema/outbox; Medium for handlers/config; Low for docs.

## Stage 3 — Test-first implementation
Added `tests/test_agent_files.py` covering discovery, URL validation, path sanitization, exact multipart upload, redirect/response rejection, timeout classification, staging read/symlink, atomic outbox ownership, trigger mirroring, owner mismatch, duplicate rejection, caption dedupe, following text, disabled flag, and permanent upload failure.

## Stage 4 — Verification evidence
| # | Criterion | Class | What ran | Result | Command/artefact |
|---|---|---|---|---|---|
| 1 | Agent discovery/upload | E3 | `python -m pytest -q tests/test_agent_files.py` | PASS | 45 passed |
| 2 | Staging read | E3 | same focused file | PASS | `test_staging_store_read_checks_size_and_rejects_symlink` |
| 3 | Outbox ownership/trigger | E3+E4 | focused + full suite | PASS | `test_outbox_owns_attachment_batch_and_trigger_mirrors_delivery`; full suite |
| 4 | Caption/text paths | E3 | focused | PASS | `test_caption_dispatch_ignores_already_processed_attachment_update`, `test_send_prompt_appends_remote_paths_to_persisted_text`, `test_accompanying_text_dispatches_batch_when_remote_delivery_enabled` |
| 5 | Disabled flag | E3 | focused | PASS | `test_post_claimed_fails_closed_when_remote_delivery_is_disabled` |
| 6 | Static/full/gates | E1+E3+E4 | pyflakes, compileall, bandit, pip-audit, pytest, gates | PASS | see commands below |

```text
$ python -m pytest -q
3218 passed, 60 subtests passed in 315.47s

$ python -m pyflakes bot/ automation/ tools/ main.py tests/
PYFLAKES_EXIT:0

$ python -m compileall -q bot automation tools main.py
COMPILE:0

$ python -m bandit -q -r bot/agent_files.py bot/outbox.py bot/handlers.py bot/db.py bot/attachments.py bot/app.py bot/config.py -lll -s B613
BANDIT_EXIT:0

$ python -m pip_audit -r requirements-dev.txt
No known vulnerabilities found

$ python3 tools/check_quality_gates.py
quality gates: OK
GATES_EXIT:0

$ git diff --check
DIFFCHECK:0
```

## Stage 5 — Code quality / self-review
- Removed no working checks; no dependency changes; no debug output; no secrets.
- One pre-existing brittle test was corrected: `tests/test_callback_refs.py` now checks the log **message** for user id `42`, not `caplog.text` (which includes the line number `8342`).
- No independent review was performed. Self-review is E0/E1 quality control only.

## Stage 6 — Delivery gate
- Status: **DONE (implementation)** at the declared E3/E4 classes.
- `E5` CI: `UNVERIFIED` (not run; not authorized).
- `E6` independent review: `INDEPENDENT_REVIEW_BLOCKED` (no separate reviewer identity).
- `E7` owner acceptance: `UNVERIFIED` (not granted in this task).
- `E8` publication/live Agent Server E2E: `UNVERIFIED` (no production call authorized).
- Residual risk: the Agent Server session key is full-privilege and lives in memory; origin is accepted API metadata, not a configured host-suffix allowlist (B2 not implemented in this task). No live upload was attempted.

## Changed-file manifest
| Path | Change |
|---|---|
| `bot/agent_files.py` | New isolated Agent Server discovery/validation/upload client. |
| `tests/test_agent_files.py` | New focused tests. |
| `bot/attachments.py` | `StagingStore.read` bounded, no-symlink reader. |
| `bot/db.py` | `outbox.attachment_batch_id`, migration/index/trigger, atomic batch CAS, routing exception. |
| `bot/outbox.py` | Batch upload before send; worker/store/flag wiring. |
| `bot/handlers.py` | Caption dispatch, following-text dispatch, path prompt, update-id dedupe fix, bool returns. |
| `bot/app.py` | Shared `StagingStore` and worker wiring. |
| `bot/config.py` | `attachment_remote_delivery_enabled` opt-in flag. |
| `.env.example` | `ATTACHMENT_REMOTE_DELIVERY_ENABLED=0`. |
| `README.md`, `docs/OPERATIONS_RUNBOOK.md` | Config/status documentation. |
| `tests/test_callback_refs.py` | Log-message assertion fix (line-number collision). |

## Final Git state
- Branch `main`; HEAD `38123d44d45558d34496a673f40acb98f9f01b1c`; working tree contains the task-owned diff only.
- No commit, push, PR, merge, release or deploy.

## Next step
- Owner review/acceptance, then run one authorized live Termux/Agent Server upload and CI on an `agent/*` branch.

---

# PROGRESS — OHB2-FILE-SENDING-P0 (2026-12-13)

## Status
`PARTIAL` — قرارات المالك والوثائق وسكربت Termux جاهزون. **المرحلة 0 لم تُنفَّذ بعد**،
ولا يوجد أي تنفيذ لرفع الملفات أو تعديل قاعدة البيانات/outbox/handlers.

## Goal
فتح القرارات المانعة لخطة إرسال الملفات والنص معًا، وتجهيز تجربة Termux حقيقية واحدة،
دون تفعيل التسليم البعيد أو النشر.

## Acceptance criteria
1. قرارات 2026-12-13 مسجَّلة في سجل P0 مع حفظ التاريخ وتمييز الإحلال داخل نطاق الخطة. ✅
2. README ووثيقة المعمارية وهذا الملف يعكسون `PHASE_0_PENDING` وحدود التصريح. ✅
3. `python3 tools/check_quality_gates.py` ينجح فعليًّا. ✅
4. Commit وثائق فقط، بلا كود تطبيق أو تعديلات قاعدة/outbox/handlers. ✅
5. سكربت Termux آمن يقرأ `.env` ولا يطبع الأسرار، ولا يعيد المحاولة تلقائيًا. ✅
6. لا push على `main`، ولا merge/PR/نشر، و`ATTACHMENT_REMOTE_DELIVERY_ENABLED=0`. ✅

## Baseline
- Branch: `agent/send-files` from `main` @ `2827c96` (يحتوي ملفي المصدر).
- Worktree قبل التعديل: نظيف.
- `main` لم يُلمس.

## Changes
- `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md`: §14 جديدة بتاريخ 2026-12-13 (D-09-R3،
  D-10-R1، D-11-R1، D-14-R1، D-05-R1/D-06-R1، D-24-R1، D-01-R1/D-16-R1، D-02-R1/D-03-R1/D-04-R1،
  D-22-R1، D-31-R1، D-34-R1/D-34-R2، D-12-R1، D-07-R1/D-08-R1، D-19-R1).
- `README.md`: حالة P0 الحالية `PHASE_0_PENDING` مع حفظ النص التاريخي.
- `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md`: ملاحظة 2026-12-13 و§29.
- `.agent/PROGRESS.md`: هذا القسم.
- `tools/termux_file_upload_spike.sh`: سكربت المرحلة 0 (غير منفَّذ حيًّا).
- `docs/spikes/TERMUX-FILE-UPLOAD-SPIKE.md`: تعليمات Termux والتحقق.

## Verification
- `python3 tools/check_quality_gates.py` → يُسجَّل بعد التعديل.
- لا pytest مطلوب لتغيير وثائقي، ولا ادّعاء نجاح رفع حقيقي.
- المرحلة 0: `UNVERIFIED` حتى يرسل المالك نتيجتها.

## Not done / blocked
- لا `bot/agent_files.py`، ولا migrations، ولا outbox/handlers، ولا تفعيل `ATTACHMENT_REMOTE_DELIVERY_ENABLED`.
- لا push/merge/PR/deploy.
- Notion: غير متاح (لا token/MCP)؛ لن يُدَّعى تحديثه.

## Next
1. المالك ينفّذ سكربت Termux على محادثة اختبار.
2. يرسل النتيجة المنقّاة: hostname + trusted suffix، نجاح الكتابة/القراءة، البقاء بعد pause/resume.
3. بعد التحقق فقط تبدأ مرحلة القاعدة/`agent_files.py`/outbox/handlers.

---

# PROGRESS — OHB2-DEF001-POST-AUDIT-HARDENING (2026-12-11)

## Goal
معالجة ملاحظات E6 دون إعادة فتح العزل المُتحقَّق: توثيق مصدر صحيح، إصلاح تأكيدات ضعيفة،
اختبارات سباق حتمية، تمرير أوامر حقيقية، وإغلاق سباق التصنيف→القبول.

## Acceptance criteria
1. F-1: لا docstring/تعليق يصف الحجب على نطاق المالك كقاعدة عامة؛ النص يطابق العزل بالمحادثة + fail-closed للارتباط غير الموثوق. ✅
2. T-1/T-2: لا `if False else True` ولا `len(kw)==2`؛ التأكيدات تفشل تحت التخريب. ✅
3. T-3: اختبارات تمر عبر `Application.process_update` للـCommandHandler الحقيقي. ✅
4. T-4: سباقان حتميان (cancel-wins / reaper-wins) بلا `sleep`/barrier احتمالي. ✅
5. F-5: قبول البرومت يعيد التصنيف ذرّيًا داخل `BEGIN IMMEDIATE`؛ لا صف outbox عند الحجب. ✅
6. F-2: مصدر السلطة موثّق بصدق كـUNVERIFIED؛ لا ادعاء اعتماد. ✅
7. الحزمة الكاملة + gates + pyflakes/bandit نظيفة. ✅ (4245 passed؛ pyflakes 0؛ bandit High 0؛ gates OK؛ diff-check نظيف)
8. لا كسر للسلوك المُتحقَّق: كل اختبارات DEF001 تظل خضراء. ✅ (مبدئيًا 82)

## Changes
- `bot/db.py`: تصحيح تعليق/docstrings؛ `AttachmentStateChangedAtAcceptance`؛ `block_on_attachment_state` في `add_or_group_outbox` مع إعادة تصنيف ذرّية.
- `bot/handlers.py`: استيراد الاستثناء؛ `_send_prompt` يحوّل السباق إلى `rejected_ineligible` + رسالة unresolved؛ تصحيح docstring.
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py`: T-1/T-2 + ضابط سلبي حتمي.
- `tests/test_ohb2_def001_reaper.py`: استبدال سباق barrier بسباقين حتميين.
- `tests/test_ohb2_def001_command_dispatch.py` (جديد): 5 اختبارات dispatch حقيقية.
- `tests/test_ohb2_def001_f5_acceptance_race.py` (جديد): 4 اختبارات سباق قبول.
- `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md`: قسم Provenance.
- `docs/OPERATIONS_RUNBOOK.md`: سلوك سباق القبول.
- `docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md`: §9.

## Verification
- Focused: **82 passed** ثم **83 passed** بعد إضافة ضابط T-1 الحتمي (5 command + 4 F-5 + 74 prior/updated).
- Mutation controls (restored + SHA-verified): F-5 guard disabled → 2 fail/2 pass؛ unresolved scoping disabled → T-1 control fails؛ `message_id` renamed → T-2 fails؛ registration removed → 4 dispatch fail؛ unconditional reaper CAS → cancel-wins fails؛ cancel-expired allowed → reaper-wins fails.
- Full suite: **4245 passed, 0 failed, 0 skipped** (350.35s).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` → 0.
- `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` → No issues identified (High 0).
- `python3 tools/check_quality_gates.py` → OK (G1–G7).
- `git diff --check` → نظيف.
- CI: NOT RUN (no push). E6: BLOCKED. E7: not granted. Notion: not connected.

---

# PROGRESS — OHB2-DEF001-FINAL-VERIFICATION (2026-12-11)

## Goal
تحقق مستقل عدائي من إغلاق `OHB2-DEF001-FINAL`: عزل المحادثات لكل حالات المرفقات، إلغاء `intent_recorded` المُدقَّق، وسلامة الـreaper — مع إغلاق فجوة اختبار الإلغاء على مستوى المعالج واختبار الـreaper.

## Status
`PARTIAL` — معايير القبول 1–6 مُستوفاة بالأدلة؛ المعيار 7 (Notion «قائمة») غير مُستوفى لأن الموصّل غير متصل. CI: **NOT RUN** (لا push بدون تصريح). **لا commit/push.**

## Acceptance criteria
1. عزل كامل بين المحادثات (كل الاتجاهات/الحالات) — ✅.
2. اختبارات إلغاء فعلية على مستوى المعالج — ✅ 18.
3. اختبارات `AttachmentReaper` مستقلة — ✅ 16.
4. صحة قرارات المالك المعدَّلة — ✅ للمحتوى، ⚠️ سلطة التعديل غير موثّقة (F-2).
5. الحزمة الكاملة + بوابات الجودة — ✅ 4234 passed؛ pyflakes 0؛ bandit High 0؛ gates OK.
6. لا عيب Critical/High في دورة حياة المرفقات — ✅.
7. توثيق + Notion — التوثيق ✅، Notion ❌ (غير متصل).

## Baseline
- `main` @ `9c8b47569efac773bdcab4dccbf6baa332ee6cd9`، tree `f9b224b7de1e2714ead5c134f4f1a342b120fbf6`، worktree نظيف.
- `origin/agent/ohb2-def001` على نفس الـcommit.
- لم يُعدَّل كود إنتاج (تحقق SHA بعد كل تخريب: `bot/db.py` `7b77868d9287…`، `bot/handlers.py` `a393aebaacd4…`).

## Done
- تدقيق مصدر كامل: `handle_text` → `_handle_accompanying_text` → `classify_attachment_routing` → `_send_prompt`؛ لا فحص بديل على نطاق المالك.
- التحقق من الثوابت الثمانية باختبارات فعلية (عزل A↔B، نفس المحادثة، fail-closed للارتباط، ثبات الهدف، منع التوجيه الخاطئ، عدم إحياء نهائي، حفظ الأدلة).
- اختبارات معالج جديدة: `tests/test_ohb2_def001_handler_cancel.py` (18).
- اختبارات reaper جديدة: `tests/test_ohb2_def001_reaper.py` (16).
- +3 اختبارات اتجاه في `tests/test_ohb2_def001_conversation_scoped_unresolved.py`.
- 8 اختبارات تخريب (M1–M8) كلها مكتشفة ومُستعادة.
- تحديث تقرير التدقيق `docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md` §8.

## Verification (أوامر ونتائج فعلية)
- `python -m pytest -q tests/test_ohb2_def001_handler_cancel.py tests/test_ohb2_def001_reaper.py` → **34 passed** ×10 (0 فشل).
- `python -m pytest -q tests/test_ohb2_def001_conversation_scoped_unresolved.py` → **38 passed**.
- حزمة DEF001/الإلغاء ذات الصلة → **331 passed**.
- `python -m pytest -q` → **4234 passed, 0 failed, 0 skipped** (354.78s).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` → 0.
- `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` → No issues identified.
- `python3 tools/check_quality_gates.py` → OK.
- `git diff --check` → نظيف.
- mutation: M1 8F، M8 9F، M2 1F، M3 5F، M4 3F، M5 11F، M6 2F، M7 2F.

## Known issues / findings
- **F-1 (LOW):** docstrings متقادمة في `bot/db.py` و`bot/handlers.py` تصف نطاق المالك القديم؛ لا أثر سلوكي — إصلاح منفصل.
- **F-2 (MEDIUM):** سلطة تعديل القرارات (تعليم المالك) غير موثّقة داخل المستودع؛ لا يُدَّعى اعتماد رسمي.
- **F-3 (INFO):** `dispatching`/`uncertain` بلا تعافٍ حتى Stage B.
- **F-4 (INFO):** بايتات `cancelled` تُحفظ دائمًا (غير قابلة للكنس).
- **F-5 (INFO):** `delivered`/`failed` بلا مُنتِج؛ اختبارات قاعدة مباشرة فقط.
- Notion: لم يُحدَّث (موصّل غير متصل). CI: NOT RUN.
- **E6:** `INDEPENDENT_REVIEW_BLOCKED` (لا مُراجع بهوية منفصلة؛ هذا التدقيق E0–E4 وليس E6). **E7:** غير ممنوح.

## Assumptions
- «Handler-level» = استدعاء `handlers.attachments_cancel` بـUpdate/Context حقيقيين (نمط الاختبارات القائمة)؛ إرسال أمر عبر `process_update` لا يوجّه CommandHandler في PTB 22.8 لأن البوت الوهمي بلا `username`، فلم يُستخدم كدليل.
- «Not verified» يُعلَن صراحةً ولا يُدَّعى نجاحه.

## Next
1. تحديث Notion «قائمة» عند توفر الموصّل.
2. إصلاح docstrings المتقادمة (F-1) في مهمة منفصلة.
3. CI عند التصريح بـpush.

---

# PROGRESS — OHB2-DEF001-FINAL (2026-12-12)

## Goal
إلغاء الحجب العابر للمحادثات لكل حالات المرفقات + مسار تعافٍ آمن ومُدقَّق.

## Status
`PARTIAL` — الكود/الاختبارات/التوثيق تمّت (4196 passed, 1 skipped). المتبقّي: لا تعافي لـ`dispatching`/`uncertain` قبل Stage B؛
CI والـNode (لا `tests/frontend`) لم تُشغَّل. فرع محلي `agent/ohb2-def001`؛ لا commit/push.
القرارات المُستبدَلة: `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md`.

---

# PROGRESS — OHB2-AUTOMATIC-CONVERSATION-REFRESH-AND-REMOVE-REFRESH-BUTTON (2026-11-24)

## Goal
Replace the manual Telegram conversation «تحديث» button with a persisted automatic refresh
that preserves the existing open/fetch/render behavior and polls every 35 seconds only while
an OpenHands agent is actively working.

## Acceptance criteria
1. Opening a conversation records its rendered message and schedules the next refresh exactly
   35 seconds later; the manual «تحديث» button and its callback wiring are removed.
2. Automatic refresh uses the existing ownership/tombstone authorization, metadata, last-exchange,
   rendering, and keyboard behavior; unchanged content causes no Telegram edit.
3. A confirmed prompt submission triggers an immediate refresh; a failed prompt does not.
4. Terminal conversations receive one final refresh and stop polling; deleted/inaccessible or
   permanently rejected views stop safely; transient failures use bounded backoff and recover.
5. Active schedules survive restart, one worker/lease prevents overlapping refreshes, and the
   existing watcher, notifier, outbox, and `last_accessed` semantics are unchanged.
6. New deterministic tests cover scheduling, changed/unchanged edits, terminal/deleted/permanent
   stops, transient backoff, prompt success/failure, restart recovery, and button removal; full
   local verification is green.

## Baseline
- Branch `main`; HEAD `857b8c3aa4ec98edba880bd4a39b8cb2f79e9717`; clean tree.
- Python: 4343 passed, 0 failed. Node: 272 passed. pyflakes: 0.

## Changes
- `bot/db.py`: added `ConversationView` and the `conversation_views` scheduling table
  (render target, content fingerprint, active flag, next check, lease, failures). Ownership
  and conversation state remain OpenHands/authorization truth.
- `bot/refresh.py`: automatic refresh service and single `ConversationRefreshWorker`. It reuses
  `authorize_conversation_detailed`, `get_last_exchange`, `format_conversation_view`, and
  `conversation_actions`; edits only when the rendered fingerprint changes; handles
  `Message is not modified`, terminal stops, tombstones/permanent rejection, and bounded
  transient/`RetryAfter` backoff.
- `bot/handlers.py`: open/`/chat` now register the actually displayed message for refresh;
  `_display_conversation_view` can return the Telegram message without changing existing
  bool callers. `last_accessed` and awaiting/outcome behavior are unchanged.
- `bot/outbox.py`: a successful prompt completion invokes an optional `on_sent` callback;
  failed/unknown prompts do not.
- `bot/app.py`: wires the refresh service, starts one refresh worker after recovery, and
  stops it on shutdown.
- `bot/keyboards.py`: removed the manual «تحديث» button and `REFRESH` constant; `open:` stays
  for lists/deletion-cancel.
- Tests/docs: added 18 deterministic refresh tests, updated button/schema-count expectations,
  README, and runbook §4 (27 tables, scheduling-only semantics).

## Verification
- Focused refresh tests: **18 passed**.
- Full Python: **4361 passed, 0 failed** (77 warnings; baseline 4343 + 18 new).
- Node frontend: **272 pass / 0 fail**.
- `pyflakes`: **0**; Bandit High: **0**; pip-audit: **no known vulnerabilities**;
  `git diff --check`: clean.
- Local Python 3.13.15 only; no live Telegram/OpenHands call, no CI run, no push/PR.

## Status
`DONE` — local implementation and verification green; independent review and live smoke test
are the remaining external steps.

---

# PROGRESS — OHB2-REMOVE-EXPORT-BUTTON-AND-EXPLANATORY-TEXT (2026-11-27)

## Goal
Permanently remove the chat-export button/feature and the explanatory copy shown when a
conversation has a reply, without changing any other bot or Mini App behavior.

## Acceptance criteria
1. No export button, `export:*` callback, handler, client method, Mini App route, frontend
   module, or export-only test remains.
2. Opening a conversation with a reply no longer appends the manual-copy/export explanatory
   paragraph; the manual-copy, full-reply, `.txt`, and Mini App copy controls still work.
3. Files, cost, followups, deletion, inbox, attachments, and pending-selection routing keep
   their existing behavior.
4. The removal is guarded by regression tests and current docs no longer advertise export.
5. Focused, full Python, frontend, lint, security, and diff checks pass.

## Baseline
- Branch `main`; HEAD `12bd85291c02fcadb9203538f1b67fbd7498070a`; clean tree before this task.
- Task 1 (`R-01`/`R-02`) was committed separately as `46622da` before this task's commit.

## Changes
- Bot: removed `EXPORT` keyboard constant/button, `export:` handler registration and
  `export_conversation` handler; removed `OpenHandsClient.export_conversation` and
  `MAX_EXPORT_BYTES`; removed the export feature flag.
- Mini App: removed `/api/v1/conversations/{id}/export`, export service method and filename
  helper, `EXPORT_CONTENT_TYPE`, the frontend export button/`export.js`, and its script tag.
- Copy: removed the explanatory paragraph appended to `_open_conversation_view`; manual-copy
  and `.txt`/Mini App controls are unchanged.
- Tests: deleted export-only tests and pruned export cases from shared suites; added
  `tests/test_export_removal.py`; renamed the remaining full-reply test to
  `tests/test_miniapp_full_reply.py` and the copy UI test to `tests/frontend/copy_ui.test.js`.
- Docs: README, `docs/API_NOTES.md`, and `docs/MINI_APP.md` no longer advertise export.

## Verification
- Focused Python suites: 581 passed.
- Full Python: **4343 passed, 0 failed** (74 pre-existing warnings).
- Node frontend: **272 pass / 0 fail** (8 export-only cases removed from the 280 baseline).
- `pyflakes`: 0; Bandit High: 0; pip-audit: no known vulnerabilities; `git diff --check`: clean.
- Residual `export`/`تصدير` grep in production/current docs: only JavaScript/Python module
  `exports` and unrelated wording remain.

## Not verified
- Python 3.11/GitHub Actions CI was not run locally (local Python 3.13).
- No live Telegram/OpenHands call.
- Independent review not performed.

## Status
`DONE` — local verification green; no push/PR/deploy.

---


# PROGRESS — OHB2-REMOVE-CHAT-FORWARDING-R01-R02-REMEDIATION (2026-11-27)

## Goal
Fix only the independent-review findings R-01 (stale last_accessed attachment/text routing while
newchat/reposearch is pending) and R-02 (silent clear-to-None routing-CAS outcome). No general
routing refactor, no commit/staging/push, no live integration.

## Acceptance criteria
1. With last_accessed=A and a pending newchat or reposearch selection, a document creates no
   attachment batch/item for A and the user receives an actionable response.
2. With the same pending selection, accompanying text records no intent against an old live batch.
3. The pending-selection check is repeated inside the attachment acceptance transaction, so a
   selection created after the handler precheck cannot accept a stale-target batch.
4. Expired pending selection is cleared through the existing awaiting lifecycle, with no fallback
   to the old last_accessed target.
5. A clear-to-None CAS race sends an explicit user response, creates no outbox row, and does not
   silently acknowledge/discard the prompt; A-to-B changes and CAS successes retain their behavior.
6. Full local verification is green and no removed forwarding/cancel/pause symbol is reintroduced.

## Baseline
- Branch `main`; HEAD `12bd85291c02fcadb9203538f1b67fbd7498070a`; tree
  `67aae5f0f1e2f9439b2c8dd5efc2ec0aee5c8f74`.
- Pre-existing untracked independent-review report was preserved.
- Implementation is local working-tree changes only; no commit/staging/push/PR/deploy.

## Completed
- `bot/handlers.py`: R-01 pending-selection prechecks for documents and accompanying text;
  expired-state clearing; clear-to-None R-02 response.
- `bot/db.py`: transaction-internal pending-selection guard for intent/append/new-batch writes.
- `bot/attachments.py`: early service rejection plus `REJECTED_SELECTION` outcome mapping.
- `tests/test_remove_chat_forwarding_r01_r02_remediation.py`: 13 deterministic regression tests.
- Verification: new 13 passed; expanded focused 995 passed; full Python 4420 passed; Node 280;
  pyflakes 0; Bandit High 0; pip-audit clean; docs parity 16 passed; `git diff --check` clean.

## Status
`DONE` — R-01/R-02 fixed locally; no commit/staging/push/PR/deploy; fresh independent review
is the next step.

---

# PROGRESS — OHB2-AUTO-REVIEW-R7 — PHASE A (2026-11-25)

## Goal
Prepare and audit live end-to-end readiness for R7 without performing any live external operation.

## Status
`R7_PHASE_A_COMPLETE` — verdict `R7_READINESS_NEEDS_FIXES`. Phase B is NOT authorized and was NOT
executed. No OpenHands/GitHub/provider/Telegram call, no worker activation, no commit/push/PR/deploy.

## Baseline
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`.
- R1–R6 work remains uncommitted: 12 modified tracked files, 38 untracked files.
- No `.env`; no `REVIEW_*`/`REVIEWER_*` environment values; no live credentials used.

## Completed
- Inspected R1–R6 source/tests/workflows/schema/runtime boundaries.
- Built external dependency matrix (OpenHands, GitHub Actions, provider, Telegram, DB/runtime).
- Designed two canary scenarios (known defect, corrected defect) and all 25 failure-injection cases.
- Ran local verification: focused R1–R6 358 passed; full Python 4182 passed; Node 280 passed;
  pyflakes 0; compileall 0; Bandit 0 High; pip-audit clean; `git diff --check` clean.
- Wrote `docs/reviews/OHB2-AUTO-REVIEW-R7-READINESS-REPORT-20261125.md` and
  `docs/reviews/OHB2-AUTO-REVIEW-R7-AUTHOR-SELF-REVIEW-20261125.md`.

## Blockers / next
- B-01 conversation→PR→SHA remains unresolved; no supported bot mapping.
- Review worker is not started by `bot/app.py`; no live activation path.
- Incomplete CI job evidence can currently reach PASS (needs a completeness assertion/test).
- Provider snapshot binding is not enforced by `ReviewRunner`; live harness must enforce it.
- No disposable repo/branch, provider credentials, or Phase B authorization.
- Next: owner decision on B-01 + job-completeness fix, then request the five Phase B approvals
  separately. Independent review remains deferred; R8 has not started.

---

# PROGRESS — OHB2-AUTO-REVIEW-R6 (2026-11-25)

## Goal
Telegram review delivery and owner interaction for completed R5 cycles: deterministic Markdown
report, concise summary + document, Details/Accept/Reject buttons, owner-only authorization, and
durable OWNER_ACCEPTANCE records separate from the R4 verdict.

## Baseline
- Branch `agent/r6-review-delivery` from `openhands-workspace-11liARbsA7OSSoFJOM2RDr`.
- HEAD `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; main/origin/main equal HEAD.
- R0–R5 work and reports are uncommitted; preserve them. No commit/push/PR/deploy.
- Pre-R6 verified state: full Python 4151 passed; Node 280; pyflakes 0; Bandit High 0;
  pip-audit clean; R5 focused 305 passed.

## Acceptance criteria
1. A deterministic Markdown report is generated only from persisted R5 cycle/stage/evidence data,
   with validated SHA provenance, findings by severity, CI/evidence/limitations, BLOCKED preserved,
   no secrets, safe escaping, bounded size, and a documented `review-<sha7>.md` filename rule.
2. R5 outbox delivers one concise Telegram summary + full report document with Details/Accept/Reject
   buttons, idempotently per cycle/report version, without false `sent` or a second sender.
3. `^review:` is registered narrowly; payloads are strict, <=64 UTF-8 bytes, and contain no secrets.
4. All actions re-check `config.is_allowed`, owner identity, chat ownership, review existence, and
   report version; unauthorized/forged/cross-conversation callbacks mutate nothing and leak nothing.
5. ACCEPT/REJECT create durable, unique OWNER_ACCEPTANCE events with stable duplicate/conflict
   behavior; technical verdict, findings, SHAs, and R5 lifecycle remain unchanged.
6. Details sends the exact persisted report version or fails closed; no fabrication/regeneration.

## Plan
1. Add minimal DB tables/columns and transactional APIs for reports, owner decisions, outbox kind.
2. Implement `bot/review/report.py` (build, filename, escaping, summary, callbacks, delivery service).
3. Extend existing outbox worker for review Telegram delivery; wire optional report service in R5.
4. Register `^review:` in `bot/app.py`; add owner-authorized handler in `bot/handlers.py`.
5. Add focused tests, negative controls, update schema docs/counts, run full verification.
6. Write R6 implementation/self-review reports; R7 not started.

## Completed
- DB: two immutable R6 tables, outbox review metadata, report/owner-decision/recovery APIs.
- Report: deterministic Markdown from persisted R5 data, filename/hash/escaping/size/secret rules.
- Delivery: existing outbox sends summary caption + document + Details/Accept/Reject buttons.
- Auth: `^review:` handler rechecks allowed user, owner, private chat, cycle chat, report version.
- Decisions: durable unique `OWNER_ACCEPTANCE`; duplicate/conflict stable; verdict/findings untouched.
- Tests/docs: R6 report/delivery/callback/worker tests, schema counts, README/runbook, R6 reports.

## Verification
- Focused R6/R5: 61 passed.
- Full Python: 4182 passed, 0 failed (74 warnings; pre-existing PTB/Starlette deprecations).
- Node: 280 pass, 0 fail.
- pyflakes: 0; compileall: 0 errors; Bandit High: 0 (7 Low/20 Medium); pip-audit: no known vulns.
- `git diff --check`: clean.

## Status
`R6_LOCAL_COMPLETE` — independent review not performed; no runtime activation; no R7.
---

# PROGRESS — OHB2-AUTO-REVIEW-R5 (2026-11-24)

## Goal
Durable conversation-wide review cycle: persisted membership/scope, leases/epochs, crash-safe
resume, bounded retries, and outbox-backed delivery. R5 wires R4 only; it does not activate the
runtime, change Telegram handlers, or perform real review/GitHub/Telegram calls.

## Acceptance criteria
1. A review cycle is persisted per conversation with explicit `conversation-wide` scope, a stable
   identity, an immutable membership snapshot, and exactly one active cycle per conversation.
2. Repeated/conflicting reservations are deterministic; a new PR observed while a cycle is active
   is persisted as pending and included in a later cycle, never silently dropped or injected.
3. Per-PR blind/adversarial stage results and SHA/CI-bound evidence survive restart; validated
   stages resume, stale evidence is invalidated, and invalid blind output never reaches adversarial.
4. Leases with tokens/epochs fence stale workers; expiry allows takeover; retryable failures are
   bounded and terminal failures/unknown delivery are never reported as PASS/sent.
5. Delivery uses the existing outbox, is created only after the verdict is durable, and has a
   unique delivery key (at-most-once intent).
6. No secrets/diff raw payloads are persisted; no runtime activation or handler changes.

## Implementation
- `bot/db.py`: R5 columns and five tables (`auto_review_memberships`,
  `auto_review_pending_memberships`, `auto_review_stages`, `auto_review_evidence`,
  `auto_review_leases`), partial unique indexes, immutable membership/evidence triggers, lease
  token/epoch fencing, retry/exhaustion terminalization, outbox review linkage, and secret scans.
- `bot/review/worker.py`: `ReviewRunner` (R4 stages persisted, resume, aggregate verdict, outbox
  intent) and `ReviewWorker` (recovery, claim/lease, bounded retry, terminal delivery).
- `bot/review/collector.py`: R3 compare/runs/jobs evidence collection bound to the exact PR
  base/head SHAs; read-only and fail-closed.
- `bot/review/evidence.py` / `schema.py`: deterministic evidence/stage fingerprints and canonical
  output serialization.
- `docs/OPERATIONS_RUNBOOK.md`: schema inventory and R5 lifecycle/lease/outbox notes.
- `tests/test_auto_review_lifecycle.py`, `tests/test_review_collector.py`: R5 focused coverage.

## Verification
- R5 + review focused: **305 passed** (`pytest -q tests/test_auto_review_lifecycle.py
  tests/test_review_collector.py tests/test_auto_reviews_db.py tests/test_review_*.py`).
- Full Python: **4151 passed, 0 failed**, 74 warnings (278.04s).
- Node: **280 pass / 0 fail**.
- `pyflakes`: 0; Bandit High: **0**; pip-audit: no known vulnerabilities; compileall: 0;
  `git diff --check`: 0.

## Not verified / residual risks
- **Independent review NOT performed.** This is author self-review + automated tests only; no
  `INDEPENDENT_REVIEW_PASS` claim.
- Python 3.11/GitHub Actions were not run locally; local runtime is Python 3.13.15.
- R5 is not wired into `main.py`/Telegram; activation, handler integration, and Autopush remain
  future work.
- Redaction remains pattern-based; false negatives remain a residual risk inherited from R3/R4.

## Status
`R5_IMPLEMENTED_PENDING_INDEPENDENT_REVIEW` — local verification green; no commit/push/PR/deploy.

---

# PROGRESS — OHB2-AUTO-REVIEW-R4 (2026-11-24)

## Goal
Isolated review engine: blind review, adversarial review, strict schemas, evidence validation,
and deterministic verdict. No worker/leases, no scope selection, no runtime activation, no R5.

## Baseline (recorded before R4 edits)
- Repo `/workspace/project/OpenHandBot`; branch `openhands-workspace-11liARbsA7OSSoFJOM2RDr`.
- HEAD = `main` = `origin/main` = `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`.
- Working tree was not clean: R2 tracked modifications (config/db/docs/tests/env/README), R1
  `verify.yml`, R0E/R0F/R1/R2/R3 reports, and R3 `bot/review/` + tests were present. All preserved.
- Pre-R4 verified state: R3 focused 86 passed; R2/parity 101 passed; full suite 3995 passed;
  Node 280; pyflakes 0; Bandit High 0; pip-audit clean.
- R2 config: `reviewer_provider`, `reviewer_api_base`, `reviewer_api_key`, `reviewer_model`,
  `review_max_input_chars`, immutable `AutoReviewProviderSnapshot`.
- R3 interfaces: `bot/review/github.py` (read-only, SHA-bound) and `bot/review/redact.py`.
- D1 preserved: one reviewer model, two calls, blind/adversarial separation, deterministic verdict,
  provider-neutral adapter.
- D2 unresolved: no conversation-wide/per_pr choice; R4 operates on explicit input only.
- D3: R0E proposals are not approved architecture; implement only safe compatible subset.

## Acceptance criteria
1. Blind input contains only approved blind data; OpenHands report/verdict and adversarial output
   are structurally absent.
2. Adversarial input contains validated blind output, OpenHands report, diff/CI/architecture
   evidence; it cannot rewrite blind output.
3. Provider adapter binds the immutable snapshot, keeps credentials out of repr/errors/logs,
   bounds timeouts/request/response, handles failures, and performs no real calls in tests.
4. Strict versioned schemas reject malformed, incomplete, oversized, duplicate, contradictory, and
   unknown/unsupported output; malformed output never becomes PASS.
5. Evidence validation ties accepted findings to exact diff paths/lines/SHAs/CI IDs; stale SHA,
   invalid paths/lines, or missing evidence blocks or rejects as specified.
6. Deterministic verdict follows fixed precedence and ignores model-provided verdicts; oversized
   diffs split only at file boundaries with deterministic coverage or BLOCKED.

## Implementation
- `bot/review/schema.py`: strict `r4.v1` blind/adversarial schemas, duplicate-key rejection,
  bounded fields, typed findings/challenges, explicit stage/assessment consistency.
- `bot/review/prompts.py`: separate immutable blind/adversarial inputs, injected build errors,
  source manifests, content-derived fences, R3 redaction before egress, deterministic file-boundary
  chunking and reconstruction checks.
- `bot/review/llm.py`: provider-neutral `ReviewProvider` protocol, immutable R2 snapshot binding,
  bounded OpenAI-compatible HTTP adapter, no retries, one bounded schema correction, secret-safe
  errors/reprs.
- `bot/review/evidence.py`: diff hunk/path coverage, quote/SHA/CI provenance checks, adversarial
  blind-fingerprint binding, stale-SHA and incomplete-coverage blocking, R3 secret/path evidence.
- `bot/review/verdict.py`: versioned deterministic precedence table (`R4-SHA-01`, `R4-CI-01`,
  `R4-SEC-01`, `R4-FINDING-01`, `R4-BLOCK-01/02`, `R4-CI-02`, `R4-PASS-01`, `R4-NOTES-01`);
  duplicate IDs keep the highest severity; model recommendation is never an input.
- `bot/review/engine.py`: in-process blind-then-adversarial cycle with explicit evidence, stage
  validation, deterministic combining, fail-closed errors, and no worker/lease/scope code.
- `tests/test_review_schema.py`, `test_review_prompts.py`, `test_review_llm.py`,
  `test_review_evidence.py`, `test_review_verdict.py`, `test_review_engine.py`: focused R4 coverage.

## Verification (final)
- R4 focused: 123 passed (`pytest -q tests/test_review_schema.py ... tests/test_review_engine.py`).
- Full Python: 4118 passed, 0 failed, 74 warnings (213.52s).
- Node: 280 pass / 0 fail.
- pyflakes: 0; Bandit High: 0; pip-audit: no known vulnerabilities; compileall: 0;
  `git diff --check`: 0.
- Isolated negative controls (`/tmp/r4_negative_controls.py`, copy under `/tmp/r4-negative`):
  10/10 caught (CI failure, blind report leak, missing blind result, invalid line, stale SHA,
  malformed JSON, silent truncation, secret redaction bypass, provider failure, model verdict).

## Not verified / residual risks
- **Independent review NOT performed.** This is author self-review + automated/security tests only;
  no `INDEPENDENT_REVIEW_PASS` claim.
- Python 3.11 and GitHub Actions were not run locally; no push/PR/CI trigger. Local runtime is
  Python 3.13.15.
- R4 deliberately has no persistence, worker, leases, scope selection, Telegram delivery, or R5
  integration; those remain future work.
- Scope policy (conversation-wide vs per_pr) remains unresolved and not chosen by R4.
- Redaction is pattern-based; false negatives remain a residual risk (inherited from R3).
- Provider behavior is exercised with `httpx.MockTransport`; no real provider call was made.

## Status
`R4_IMPLEMENTED_PENDING_INDEPENDENT_REVIEW` — local verification green; no commit/push/PR/deploy.
No independent review PASS is claimed.

# PROGRESS — OHB2-AUTO-REVIEW-R3 (2026-11-24)

## Goal
Read-only GitHub primitives (`bot/review/github.py`) and deterministic redaction
(`bot/review/redact.py`) for the automated review pipeline. No R4, no LLM, no runtime activation.

## Baseline (recorded before edits)
- Repo `/workspace/project/OpenHandBot`; branch `openhands-workspace-11liARbsA7OSSoFJOM2RDr`.
- HEAD = `main` = `origin/main` = `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; no upstream.
- Pre-R3 tracked modifications: 8 R2 files; untracked R0E/R0F/R1/R2 artifacts and R1 verify workflow.
- `.openhands/` ignored and untouched. R1/R2 reports preserved.
- Pre-R3 full suite: 3909 passed; Node 280; pyflakes 0; bandit High 0; pip-audit clean.
- Scope policy remains unresolved: no owner decision for conversation-wide vs per_pr. R3 must not
  choose either. GitHub/redaction primitives are independent of that decision.

## Acceptance criteria
1. Read-only GitHub client: agent/* branch discovery, branch SHA, explicit compare, Actions runs by
   exact SHA, jobs, pagination, bounded timeout/size, safe errors, no token leakage.
2. SHA provenance: strict lowercase 40-hex; compare and Actions evidence tied to requested SHAs;
   branch movement explicit; no success from mere run existence.
3. Redaction: common secrets/authorization headers masked; docs/**, *.patch, *.zip,
   package-lock.json excluded; binary/traversal/malformed paths blocked; strict input bound;
   explicit truncation; diff boundaries preserved; no secret in output.
4. Tests use MockTransport/fake credentials only; full suite/static checks do not regress.
5. No commit/push/PR/deploy, no R4, no provider/LLM calls, no external egress.

## Plan
1. Baseline + scope gate (done).
2. Implement GitHub client + redaction (done).
3. Focused tests, negative controls, full verification (done).
4. Author self-review and R3 reports (done).

## Verification (final)
- R3 focused: `pytest -q tests/test_review_github.py tests/test_review_redact.py` -> 86 passed.
- R1/R2/parity: 101 passed.
- Full Python: 3995 passed (238.54s); Node: 280 pass.
- pyflakes 0; Bandit High 0; pip-audit clean; compileall 0; `git diff --check` 0.
- Negative controls in `/tmp/r3-negative`: compare SHA check, path exclusion, response cap,
  secret redaction, and traversal rejection each produced expected failures.

## Status
R3 implemented and locally verified; reports written. No commit/push/PR/deploy. Independent
review remains deferred; R4 not started. Scope policy (conversation-wide vs per_pr) still
unresolved and not chosen by R3.

# PROGRESS — OHB2-PLAN-01-APPROVE-DEFERRED-P0-AND-CONTINUE-STAGES-0-5

---

# PROGRESS — OHB2-NEW04-AUTOMATIC-MULTI-MESSAGE-PROMPT-GROUPING (2026-11-22)

## Goal
تجميع رسائل البرومت المتتالية تلقائيًا بنافذة خمول **3 ثوانٍ**، مع إعادة تشغيل
العدّاد بعد كل جزء، وإرسال الدفعة كاملة مرة واحدة بعد آخر جزء. المستخدم وافق صراحةً
على احتمال تجميع رسالتين مستقلتين داخل نفس النافذة.

## Baseline
- الفرع: `agent/ohb2-new01-cancel-race`.
- HEAD عند البدء: `efa1f02` (NEW-02 committed) — الشجرة كانت **clean**.
- NEW-01/NEW-02 محفوظان؛ لم يُلمس DEF-011 أو Mini App files.

## Design (ملخص)
- **السجل نفسه هو الدفعة:** أول رسالة تُنشئ `outbox` status=`pending`؛ كل رسالة تالية
  داخل النافذة تُضاف لنفس السجل وتُحدّث `updated_at` (عدّاد الخمول). لا جدول/worker/process جديد.
- **الدمج:** رسالة عادية + نفس `(conversation_id, chat_id)` + `updated_at` خلال 3s
  + `client_ref=None` ⇒ نفس السجل. ردّ صريح (`reply_to_message_id`) يستمر في سجل
  الرسالة الأصلية حتى خارج النافذة (NEW-02)؛ ردّ لا يطابق هدفًا لا يُدمج بالوقت.
- **التنفيذ:** الـ worker الحالي يحجز فقط عندما `updated_at <= now - GROUP_WINDOW`
  عبر `claim_outbox` الذرّي؛ لا توجد نافذة في الذاكرة.
- **الترتيب/الهوية:** عمود إضافي `telegram_message_parts` JSON يحفظ `(message_id,text)`
  ويرتّب حسب `message_id` عند توفره؛ `telegram_message_ids` يظل مرجع cleanup.
- **التكرار:** نفس `update_id` محجوب؛ نفس `message_id` في أي سجل pending لا يُضاف
  محتواه مرة ثانية. `created_at` أول جزء، `updated_at` آخر جزء.
- **الاستعادة:** `pending` يبقى بعد restart؛ `claimed` يعود `pending`؛ `sending`
  يتحول `unknown` (at-most-once) — نفس سلوك outbox القائم.
- **الإلغاء:** فحص `routing_paused` داخل `BEGIN IMMEDIATE` كما في NEW-01؛ الرسالة
  المقبولة قبل `/cancel` تبقى، والرسالة اللاحقة تُرفض.

## Done
- `bot/db.py`: `GROUP_WINDOW=3s`، دمج زمني/ردّ، `telegram_message_parts` + migration،
  dedupe حسب message identity، ترتيب الأجزاء.
- `bot/handlers.py` + `bot/outbox.py`: تحديث التوثيق/السلوك فقط، بدون worker جديد.
- `tests/test_grouping.py`: تحديث لـ NEW-04 (النافذة، الحدّ، الترتيب، العزل، worker).
- `tests/test_new04_prompt_grouping_debounce.py`: 11 اختبارات restart/recovery/dedupe/
  isolation/cancel/concurrency/debounce.
- تحديث `test_new02`, `test_4b`, `test_existing...`, sticky routing, Mini App no-ref tests
  للسلوك المعتمد الجديد مع الحفاظ على cleanup identity.

## Verification (آخر تشغيل فعلي)
- `python -m pytest -q` ⇒ **3754 passed**, 0 failed.
- Focused NEW-04/NEW-01/NEW-02/outbox/handlers ⇒ **275 passed**.
- `node --test tests/frontend/*.test.js` ⇒ **280 pass / 0 fail**.
- `pyflakes` ⇒ exit 0؛ `bandit -lll -s B613` ⇒ High **0**؛ `pip_audit` ⇒ clean؛
  `compileall` و`git diff --check` ⇒ exit 0.

## Known / next
- **Independent review NOT PERFORMED** (no genuinely separate reviewer session available);
  this is implementation + self-review only.
- لا exactly-once Telegram delivery (سلوك قائم، at-most-once).
- 3s trade-off: رسالتان مستقلتان خلال النافذة قد تُجمعان (موافقة صريحة).
- Mini App no-ref edge: الرسائل بدون `client_ref` قد تدخل التجميع؛ الواجهة الحالية
  ترسل `client_ref` دائمًا.
- تم دمج NEW-04 في `main` ومزامنته مع GitHub `main` (exact sync)؛ لا PR/Autopush.

---

# PROGRESS — OHB2-NEW02-TELEGRAM-PROMPT-GROUPING-IDENTITY-SAFETY (2026-11-22)

## Goal
منع دمج رسائل تيليجرام المستقلة في برومت واحد (وحذفها مع بعض) لمجرد وصولها خلال
`GROUP_WINDOW = 1.5s`. الدمج مسموح فقط عند وجود علاقة ردّ صريحة
(`reply_to_message_id`) لرسالة موجودة في نفس سجل `outbox` المعلّق.

## Acceptance criteria
1. رسائل مستقلة (بدون reply) ⇒ سجلات `outbox` منفصلة، IDs/ACKs منفصلة، وcleanup كل سجل
   يحذف IDs بتاعته فقط.
2. الأجزاء المترابطة بردّ صريح ⇒ سجل واحد، النص بالترتيب، IDs/ACKs محفوظة، وcleanup واحد.
3. لا حذف لرسالة غير معروفة/غير مملوكة، ولا اعتماد على الوقت وحده.
4. فشل/إعادة تشغيل/تزامن/تكرار update لا يفسد membership ولا يكرّر الحذف/الإرسال.
5. NEW-01 (إلغاء أثناء قبول البرومت) يفضل شغّال.
6. مفيش push/PR/نشر/Autopush، ومفيش تغييرات في DEF-011-A/C أو D6.

## Done
- `bot/db.py`: `add_or_group_outbox` بيجمّع فقط لو `reply_to_message_id` موجود في
  `telegram_message_ids` لسجل pending (يدوّر في كل السجلات المعلّقة، مش الأحدث فقط)؛
  الوقت ما بقاش معيار دمج. `window` محفوظ للتوافق.
- `bot/handlers.py`: تمرير `reply_to_message_id` من `update.message.reply_to_message`.
- `bot/outbox.py` + تعليقات: `GROUP_WINDOW` بقى تأخير نضج الحجز فقط، مش تجميع.
- اختبارات: `tests/test_new02_prompt_grouping_identity.py` (13 اختبار NEW-02) + تحديث
  `tests/test_grouping.py`, `test_prompt_cleanup.py`, `test_telegram_prompt_cleanup_durable.py`,
  `test_miniapp_operations.py`, `test_persistent_ready_sticky_routing.py`, `test_4b.py`,
  `test_existing_conversation_repository_context.py` للسلوك الجديد.
- NEW-01: `tests/test_new01_cancel_prompt_atomicity.py` + guard موجودان، 53 اختبار مرتبط يعدّي.

## Verification (آخر تشغيل فعلي)
- `python -m pytest -q` ⇒ **3738 passed**، 0 failed (كان 3723 قبل NEW-02).
- `node --test tests/frontend/*.test.js` ⇒ **280 pass / 0 fail**.
- `python -m pyflakes ...` ⇒ exit 0؛ `bandit ... -lll -s B613` ⇒ High **0**؛ `pip_audit` ⇒ clean.
- `compileall` و`git diff --check` ⇒ exit 0.
- بعد الدمج: `main` المحلي = GitHub `main` (نفس commit/tree عبر API)؛ الشجرة نظيفة.

## Known / next
- Telegram long-message splitting قد ينتج أجزاء مستقلة لو مفيش reply؛ ده آمن (رفض الدمج
  بالوقت) لكن UX قد يحتاج تعليم المستخدم بالردّ على الجزء الأول لتجميع صريح.
- NEW-01 + NEW-02 اتعملهم **commit محلي** على `agent/ohb2-new01-cancel-race`؛ مفيش push/PR.
- تقرير NEW-02 مطلوب تحت `docs/reviews/` قبل الإغلاق.

## Goal
تنفيذ قرار المستخدم الصريح (**Option D**): تأجيل ميزة تسليم المرفقات العامة (P0) **مؤقّتًا**،
مع الحفاظ على **الرفض الآمن** للمرفقات غير المدعومة، والسماح بمتابعة **Stages 0–5** من خطة
`OHB2-PLAN-01-TELEGRAM-ACK-AND-DELIVERY-RELIABILITY`. ده **قرار منتج صريح** لتغيير **ترتيب**
التنفيذ الأصلي (P0-first) — **مش** تفويض بإضعاف أي متطلّب أمني، و**مش** ادّعاء إن P0 خلص.

## قرار المستخدم (Option D) — مُوثَّق (Phase A)
- **التاريخ:** 2026-11-11. **المرجع الأساسي الأصلي (لا يتغيّر):** `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`.
- **الموافقة الصريحة:**
  1. تأجيل ميزة تسليم المرفقات العامة **مؤقّتًا**.
  2. الحفاظ على الرفض الآمن للمرفقات غير المدعومة (سلوك `handle_unsupported_attachment`).
  3. السماح بتنفيذ **Stages 0–5** بالترتيب الأصلي.
  4. الحفاظ على كل متطلبات P0 الأصلية كمتطلبات **مؤجّلة** قابلة لإعادة الفتح لاحقًا.
- **ترتيب التنفيذ الأصلي (P0 أولًا) اتغيّر استثنائيًا** بهذه الموافقة الصريحة فقط.
- **الحدود:** الموافقة دي **مش** موافقة على معمارية الإقرار (Option A)، ولا على تغييرات
  المخطط، ولا على قرارات المنتج المفتوحة في ADR §28 — دي لسه محتاجة موافقة منفصلة.

## حالة P0 (نصًّا — إلزامي)
`BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION`
- **P0 (تنفيذ الميزة):** **مؤجّل ومحجوب** — مش DONE/PASS/IMPLEMENTED/CLOSED.
- **الرفض الآمن للمرفقات غير المدعومة:** **مُحتفَظ به** (شغّال، مش متأثّر).
- **التصريح بمتابعة Stages 0–5:** **ممنوح**.
- **متطلبات P0 الأصلية الكاملة:** محفوظة **بدون أي حذف/تضعيف/إعادة تعريف**، عبر المرجع
  غير المتغيّر `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` (§1–§26).
  تشمل: رفع آمن لنفس المحادثة الحالية، الحفاظ على ارتباط المستودع/المحادثة، منع إنشاء
  محادثة/تسليم مكرّر، تخزين معلّق دائم + نافذة 15 دقيقة، تعامل آمن مع النتائج الغامضة،
  الانتهاء/التنظيف، حماية النوع/الحجم/المسار/الملكية/حدود المحادثة، منع استخدام اعتماد
  واسع الصلاحية، منع أصل غير موثوق/SSRF، و**مفيش** worker أو قاعدة جديدة.

## شروط إعادة فتح P0 (مستقبلًا)
يتفتح P0 تاني بس لما **واحد** من دول يتحقّق (موثّق في `OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` §26.3):
1. **قرار منتج** بإلغاء التأجيل والرجوع لمتطلبات P0 الأصلية، **أو**
2. توفّر **اعتماد رفع محدود الصلاحية** (بدون قدرة تنفيذ أوامر) **و** **allowlist لأصل
   agent-server ثابت وموثوق** **و** موافقة معمارية على تكامل ثانٍ/جدول جديد.

## Acceptance criteria (المهمة دي)
1. قرار Option D مُوثَّق في المستندات المرجعية (PROGRESS + proposal P0)، وحالة P0 بالضبط
   `BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION`، ومتطلبات P0 الأصلية محفوظة بالمرجع.
2. Stage 0: خط أساس متحقَّق منه (git + بوابة كاملة) على الشجرة الفعلية، بأوامر/أكواد خروج/
   أعداد حقيقية.
3. Stage 1: تحديث ADR الإقرار بحدّ الموثوقية وسلوك الفشل وقاعدة البادئة المؤهّلة الأطول،
   مع تمييز الإقرار عن التسليم الخارجي، وقبل Stage 2.
4. Stages 2–5: تُنفَّذ بالترتيب، أو تُسجَّل بصدق كـ **محجوبة/مؤجّلة** بسبب بوابة الموافقة
   المعمارية/المخطط/المنتج — **بدون** تنفيذ يخالف القيود.
5. مفيش كسر للسلوك الشغّال (الرفض الآمن للمرفقات + كل الاختبارات القائمة).
6. مفيش commit/push/PR/نشر/نداءات إنتاج.

---

## حالة الخطة النهائية — `COMPLETED_WITH_EXPLICIT_DEFERMENTS` (2026-11-11)
المهمة: `OHB2-PLAN01-STAGE5-FORMAL-CLOSURE-AND-PLAN-RECONCILIATION` (توثيق فقط — بلا كود/اختبارات/مخطط).
المصدر المرجعي الأصلي لنصّ خطة `OHB2-PLAN-01-TELEGRAM-ACK-AND-DELIVERY-RELIABILITY`: **مُزوَّد من
صاحب المشروع** (خارج المستودع — مفيش ملف خطة أُضيف، ولا إعادة كتابة لسجلات تاريخية).
شرط الإغلاق الأصلي (§6): «تم حسم SW-02 بدليل أو إبقاؤه صراحةً UNKNOWN مع مالك ومصدر مطلوب».

| المكوّن | الحالة | النوع |
|---|---|---|
| P0 | `BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION` | قرار منتج صريح (Option D) — **غير منفَّذ** |
| Stage 0 | `DONE` | خط أساس متحقَّق منه (git + بوابة كاملة) |
| Stage 1 | `DONE` (ADR §30 v4) — مراجعة ذاتية | توثيقي |
| Stage 2 | `PASS_WITH_NOTES` | مُنفَّذ + مراجعة عدائية مستقلة |
| Stage 3 | `PASS_WITH_NOTES` | مُنفَّذ + تحقق احتفاظ مستقل |
| Stage 4 | `PASS` | مُنفَّذ + مراجعة عدائية مستقلة (PASS) |
| Stage 5 / SW-02 | `CLOSED_WITH_EXPLICIT_UNKNOWN — SOURCE REQUIRED` | حسم صريح UNKNOWN بقرار الخطة (§6) |

**لماذا `COMPLETED_WITH_EXPLICIT_DEFERMENTS` (وفق §6):**
- كل المراحل القابلة للتنفيذ ومعرَّفة بما يكفي (**0–4**) اكتملت (مُنفَّذة، ومُراجَعة مستقلًّا حيث ينطبق).
- **P0 مؤجّل عن قصد** بقرار منتج صريح — **مش** منفَّذ، ومتطلباته الأصلية محفوظة بالمرجع غير المتغيّر.
- **SW-02 غير معروف** — **مش** منفَّذ، ويحتاج **مصدرًا موثوقًا** قبل أي تنفيذ مستقبلي.
- الاستثناءان **مسجَّلان صراحةً** ⇒ الاستثناءات استثناءات مُعترَف بها، **مش** ادّعاء إتمام عمل مؤجّل/غير معروف.

**ممنوع:** وصف الخطة بـ «DONE» مجرّدة، أو أي ادّعاء بأن P0/SW-02 اتنفّذوا/اتصلّحوا/نجحوا.

---

## Stage 0 — خط الأساس (متحقَّق منه على الشجرة الفعلية)
- Branch `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c` == `origin/main`؛ divergence `0 0`.
- Modified (tracked): `.agent/PROGRESS.md`، `README.md`، `bot/app.py`، `bot/handlers.py`. Untracked: ملفا `docs/proposals/*`، `tests/test_unsupported_attachment_rejection.py`.
- البوابة (على الشجرة الفعلية قبل تغييراتي الوظيفية):
  - `.venv/bin/python -m pytest -q` ⇒ **2474 passed**، 72 warnings (exit 0).
  - `node --test tests/frontend/*.test.js` ⇒ **219 pass / 0 fail**.
  - `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit **0**.
  - `.venv/bin/python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0** (Medium 17، Low 5).
  - `.venv/bin/python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.

## Stage 1 — ADR (مُنجَز، توثيقي)
- أُضيف **§30 (v4)** إلى `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md`: حدّ الموثوقية،
  سلوك كل الحالات (نجاح/جزئي/استثناء/BUSY/فشل دائم/انهيار/مكرّر/صندوق/مفيش handler)، قاعدة
  «أطول بادئة مؤهّلة متّصلة»، تمييز الإقرار عن التسليم الخارجي، الفجوات المفتوحة، وبوابة Stage 2.

## Stage 2 — تنفيذ الإقرار: `DONE` (مُنفَّذ — Option A + حدّ دائم)
- **مُنفَّذ** بالقرارات المعتمدة D0–D5: `Application` بـ `updater(None)` (مفيش Updater ⇒ مفيش poller
  تاني)، وحلقة `getUpdates` مخصّصة جديدة في `bot/polling.py` (`TelegramPoller`/`run_bot`)، و`main.py`
  بينده `asyncio.run(run_bot(app))`.
- `deleteWebhook(drop_pending_updates=False)` + استئناف من `B+1` أو `None` (**حفظ المعلّق**؛ بديل صريح
  لقرار OHB2-02 القديم `drop_pending_updates=True`).
- الحكم من **نتيجة دائمة مُـcommit** (`db.update_outcome`)، والافتراضي `partial_or_unknown`
  (fail-closed)؛ `commit_batch_outcomes` بحدّ **مونوتوني** ذرّي.
- **حلّ فجوة §22.2 (Option 2):** fallback `handlers.handle_unmatched_update` (آخر group 0) بيسجّل
  `explicitly_ignored` للتحديثات غير المطابقة (مايكتبش فوق نتيجة محفوظة، ومايحوّلش استثناء لتجاهل)
  ⇒ مفيش حجب أبدي. `ALLOWED_UPDATES=("message","callback_query")`.
- **اختبارات:** `tests/test_stage2_custom_polling.py` (32، مُثبَت بالطفرة). تحديث `test_startup_policy.py`.
- **لم يُنفَّذ (خارج النطاق):** §28.4 مخطط `ack_offset_submitted/confirmed` + علم poison. مفيش ادّعاء
  exactly-once خارجي.

## Stage 3 — الاحتفاظ الآمن: `DONE` (مُنفَّذ بعد Stage 2)
- **الخطر قبل:** `prune_processed_updates` كان بيشيل أقدم الصفوف **بغض النظر عن الحدّ**. كان آمنًا
  **بس** لأن الحدّ مش مربوط بحلقة (مفيش تقدّم offset مبني عليه). بعد Stage 2 الحدّ بقى **مؤثّرًا**
  ⇒ التقليم الأعمى بقى **غير آمن** (ممكن يشيل صف لسه محتاجينه للديدَب قبل تأكيده عند تيليجرام).
- **الإصلاح (أصغر تغيير آمن):** `Database.prune_processed_updates(keep, boundary)` بقى بيشيل صفوف
  `update_id <= الحدّ` **بس** (الذيل غير المؤكَّد يفضل دايمًا)، و`keep` بيسيب أحدث `keep` صف من اللي
  `<= الحدّ` بس، ومفيش حدّ ⇒ **no-op**. النداء في `_post_init` بيقرا `get_acknowledgment_boundary()`.
- **اختبارات:** 4 في `tests/test_duplicate_update_dispatch.py` (no-op بلا حدّ / `keep=None` /
  الذيل فوق الحدّ محفوظ / نافذة `keep` تحت الحدّ) + 2 في `tests/test_app.py` (ربط الـ post_init).
  **إثبات طفرة:** شيل فلتر الحدّ ⇒ 1 يفشل؛ فرّغ فرع `keep=None` من الحدّ ⇒ 2 يفشلان.

## Stage 4 — استرجاع show_status/show_cost: `DONE` (إصلاح عيب مؤكّد)
- **العيب المؤكّد:** `show_status`/`show_cost` كانوا بيسجّلوا نتيجة **بس** على مسارات الفشل
  (`mark_display_failed`) والرفض (`mark_explicitly_ignored`)، والمسار **الناجح** كان بيرجع
  **بلا أي نتيجة** ⇒ غير مؤهّل (fail-closed) ⇒ **حجب الحدّ من غير سبب**، على عكس كل مسارات
  العرض التانية (`open_conversation`/`copy_reply`/`full_reply`).
- **الإصلاح (أصغر تغيير آمن):** `mark_explicitly_ignored(update, context)` بعد نجاح العرض في
  الاتنين (النجاح = قراءة/عرض، مفيش نية دائمة ⇒ نفس تصنيف الإخوة).
- **اختبارات:** 4 جديدة في `tests/test_manual_polling_handler_outcome_coverage.py` (نجاح
  status/cost ⇒ `explicitly_ignored` ومؤهّل؛ cost not-found ⇒ تجاهل؛ فشل عرض cost ⇒
  `failed_transient` غير مؤهّل). **إثبات طفرة:** حذف السطرين ⇒ الاختبارين الجديدين يفشلان.
- **بند يحتاج قرار (غير مُنفَّذ):** «تسليم النتيجة الفاشل غير مرئي للمستخدم» (لا يوجد زر
  تحديث مخصّص/إشعار). عرض `status` بيوفّر «تحديث» (open) كإجراء إعادة محاولة، لكن **مفيش**
  تسجيل/إشعار صريح للمستخدم بفشل التسليم. الإضافة دي **ميزة جديدة/تغيير سلوك** ⇒ **محتاج
  قرار** (لم يُنفَّذ).

## Stage 5 — SW-02: `UNKNOWN / NEEDS SOURCE`
- بحث شامل في المستودع (`grep -rn "SW-02"`) + تاريخ الـ git (`git log -S`) + كل `docs/reviews/*`:
  **مفيش أي تعريف** لـ SW-02. الموجود بس إشارتان في `.agent/PROGRESS.md` بتقولا إنه **مؤجّل (LOW)**
  وأن SW-04/SW-05 اتنفّذوا «بدون لمس SW-02».
- مقارنة: SW-01/03/04/05/06/07 **لها تعريفات** في `tests/*.py`؛ SW-02 **مالوش**.
- **النتيجة:** `SW-02 = UNKNOWN / NEEDS SOURCE` — **مفيش اختراع لمعنى**، و**مفيش إغلاق صامت**.
- **الإغلاق الرسمي (2026-11-11):** `CLOSED_WITH_EXPLICIT_UNKNOWN — SOURCE REQUIRED` — التفاصيل الكاملة
  (السبب/المالك/المصدر المطلوب/شرط إعادة الفتح/منع الاستنتاج) في «### Stage 5 / SW-02» أسفل هذا الملف.

## المراجعة والتحقق (Phase H)
- البوابة الكاملة بعد التغيير: pytest/node/pyflakes/bandit/pip-audit (النتائج في تقرير المهمة).
- **مراجعة ذاتية فقط** — **مفيش** مراجع مستقل.

## إغلاق موثَّق — Stage 2 و Stage 3 + تدقيق Stage 4 / Stage 5 (2026-11-11)
المهمة: `OHB2-STAGE2-STAGE3-CLOSURE-AND-STAGE4-STAGE5-STATUS-AUDIT` (قراءة/تدقيق فقط — بلا تعديل كود).
الأساس المرجعي غير المتغيّر: `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`؛ فرع
`openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4` (كما هو، مفيش commit جديد).

### Stage 2 — قبول: `PASS_WITH_NOTES` (مراجعة عدائية مستقلة)
- **الاستطلاع الوحيد:** `Application` بـ `updater(None)` ⇒ مفيش Updater؛ حلقة `getUpdates` مخصّصة واحدة
  في `bot/polling.py` (`TelegramPoller`/`run_bot`)، و`main.py` بينده `asyncio.run(run_bot(app))`.
  مفيش poller/worker ثانٍ. (مفيش ادّعاء exactly-once خارجي — at-most-once + إعادة تسليم idempotent.)
- **الإقرار الدائم + الحدّ المونوتوني:** الحكم من نتيجة مُـcommit (`db.update_outcome`)، الافتراضي
  `partial_or_unknown` (fail-closed)؛ `commit_batch_outcomes` بمعاملة واحدة + حارس مونوتونية (مايتراجعش).
- **الـ fallback الآمن:** `handle_unmatched_update` بيسجّل `explicitly_ignored` للتحديثات غير المطابقة
  (مايكتبش فوق نتيجة محفوظة، ومايحوّلش استثناء لتجاهل) ⇒ مفيش حجب أبدي.
- **سياسة الاستئناف:** من `B+1` أو `None`؛ `deleteWebhook(drop_pending_updates=False)` (**حفظ المعلّق**).
- **حالة المراجعة المستقلة:** `PASS_WITH_NOTES` (مراجعة عدائية مستقلة على `907b20d`، بلا HIGH/CRITICAL
  مفتوح بعد الإصلاح). الأساس المستقل: pytest 2516، node 219، pyflakes 0، bandit High 0، pip_audit clean.
- **عيب HIGH (الإقرار):** `OHB2-STAGE2-HIGH-ACK-BLOCKING-FIX` — مسارات الرفض النهائي/فشل العرض في
  `open_conversation`/`copy_reply`/`full_reply` كانت بترجع **بلا نتيجة دائمة** ⇒ `partial_or_unknown`
  (غير مؤهّل) ⇒ الحدّ/الـ offset يتجمّد ⇒ إعادة تسليم أبدية + حجب head-of-line. **مُصلَح** (بلا commit):
  تسجيل نتيجة صريحة (`explicitly_ignored` للرفض النهائي؛ `failed_transient` لفشل العرض)، والفشل
  التشغيلي (5xx/429/بلا كود) لسه **ينتشر** (SW-07) قبل التسجيل ⇒ مستحيل يتحوّل لتجاهل كاذب.
- **التحقق المستقل للإصلاح:** مراجعة عدائية مستقلة (قراءة فقط) — قبول `PASS_WITH_NOTES`؛ الدليل:
  `tests/test_stage2_high_ack_blocking_fix.py` (25 اختبار، قاعدة حقيقية + `TelegramPoller` E2E)،
  **إثبات طفرة مُعاد إنتاجه مستقلًّا: 16/25 يفشلون بلا الإصلاح**؛ البوابة الكاملة **2541 passed**،
  node 219، pyflakes 0، bandit High 0، pip_audit clean. **الإصلاح لسه غير مُودَع (uncommitted) — مش منشور.**
- **حدّ poison الموروث (fail-closed، موثَّق):** إشعار غير قابل للتسليم دائمًا ممكن يحجب الحدّ لحد تسوية
  يدوية — سلوك مقصود (ADR §10/§18.6/§8). **§28.4 (تجاوز poison + `ack_offset_submitted/confirmed`)
  مؤجّل بقرار منفصل — غير مُنفَّذ.**

### Stage 3 — قبول: `PASS_WITH_NOTES` (تحقق احتفاظ مستقل)
- **التقليم الواعي بالإقرار:** `Database.prune_processed_updates(keep, boundary)` بيشيل صفوف
  `update_id <= الحدّ` **بس**؛ **مفيش حدّ ⇒ no-op** (مفيش تقليم بلا حدّ دائم)؛ الذيل `> الحدّ`
  (غير المؤكَّد) **يتفضل دايمًا**؛ `keep` سقف إضافي جوّه `<= الحدّ` بس.
- **حالة المراجعة المستقلة:** `PASS_WITH_NOTES` (تحقق مستقل: no-op بلا حدّ، الذيل محفوظ، نافذة `keep`،
  مونوتونية). **إثبات طفرة:** شيل فلتر الحدّ ⇒ 1 يفشل؛ فرّغ فرع `keep=None` من الحدّ ⇒ 2 يفشلان.
  **`bot/db.py` ما اتلمسش في تعديل Stage 2-HIGH (0 تغيير) ⇒ Stage 3 سليم.**

### Stage 4 — `DONE` (تدقيق مصدر + اختبار، على `907b20d`)
- `show_status`/`show_cost` بيسجّلوا `mark_explicitly_ignored` **بس بعد نجاح العرض**؛ فشل العرض ⇒
  `mark_display_failed` ⇒ `failed_transient` (غير مؤهّل، مفيش نجاح كاذب). الاستثناءات **ما بتتحوّلش**
  لنجاح (بترفع للـ error handler اللي بيسجّل `failed_permanent`). **التحقق:** 6 اختبارات في
  `tests/test_manual_polling_handler_outcome_coverage.py` (نجاح status/cost ⇒ مؤهّل؛ cost not-found
  ⇒ تجاهل؛ فشل عرض cost ⇒ `failed_transient` غير مؤهّل) — **كلها بتنجح**؛ الكود مطابق للمقبول.
- **بند مرصود (LOW، غير مُنفَّذ، سلوك قائم على `907b20d`):** عند فشل upstream تشغيلي (5xx/429) في
  `_authorized_conversation`، `show_status`/`show_cost` بيعرضوا رسالة الخطأ ويسجّلوا `explicitly_ignored`
  (مؤهّل) بدل ما يرفعوا — **عكس `open`/`copy`/`full`** اللي بيرفعوا (`OperationalApiFailure`). الأثر:
  تحديث عرض فاشل تشغيليًا يُقَرّ (at-most-once) بدل إعادة محاولة؛ **مفيش نجاح كاذب**، ومفيش أثر على
  معمارية الإقرار. **مش عيب Stage 4** (بند رفض/عرض، خارج «نجاح العرض»). إصلاحه تغيير سلوك يحتاج قرار
  ⇒ **مؤجّل، لم يُنفَّذ.**

### Stage 5 / SW-02 — `UNKNOWN / NEEDS SOURCE`
- **المصادر المفحوصة:** كل المستودع (`grep -rn "SW-02"`)، تاريخ الـ git (`git log --all -S "SW-02"`)،
  كل `docs/*` و`docs/proposals/*` و`docs/reviews/*`، وملفات الاختبارات `tests/test_sw*.py`.
- **النتيجة:** **مفيش تعريف موثوق** لـ SW-02. نصّ الخطة الأصلي `OHB2-PLAN-01-TELEGRAM-ACK-AND-DELIVERY-RELIABILITY`
  **غير موجود في المستودع** (المعرّف ظهر في نص المهمة + آرتيفاكتات سابقة فقط) ⇒ **مفيش مصدر أصلي**.
  SW-01/03/04/05/06/07 **لها تعريفات** في `tests/*.py`؛ **SW-02 مالوش**. الإشارات الوحيدة هي
  **إحالات ذاتية في هذا الملف** («مؤجّل LOW»، «SW-04/05 اتنفّذوا بدون لمس SW-02»).
- **القرار:** **`SW-02 = UNKNOWN / NEEDS SOURCE`** — **مفيش اختراع لمعنى**، و**مفيش تنفيذ**. إغلاقه
  محجوب على توفّر مصدر موثوق.

#### الإغلاق الرسمي — `OHB2-PLAN01-STAGE5-FORMAL-CLOSURE-AND-PLAN-RECONCILIATION` (2026-11-11)
- **الحالة الرسمية:** **`CLOSED_WITH_EXPLICIT_UNKNOWN — SOURCE REQUIRED`**.
- **السبب:** مفيش تعريف أصلي لـ SW-02 في أي مصدر موثوق قابل للوصول (المستودع + تاريخ git الكامل +
  سجلات GitHub: Issues/PRs/commits/comments/reviews/branches؛ **0** إشارة لـ SW-02 في كود/اختبارات/
  docs؛ الـ 23 إشارة كلها **ذاتية** في `.agent/PROGRESS.md` و`.openhands/memory/*`).
- **المالك المسؤول (دور):** **Project Owner / Original Plan Author** (دور — **مش** فرد مُختلَق).
- **المصدر المطلوب:** تعريف مهمة SW-02 الأصلي أو الـ handoff الأصلي، ويشمل: العنوان الدقيق، السلوك
  المطلوب، النطاق والاعتماديات، الاستثناءات/القيود الصريحة، معايير القبول.
- **شرط إعادة الفتح:** أن يزوّد صاحب المشروع المصدر الموثوق (أعلاه). لحد ساعتها: **مفيش تنفيذ**.
- **ممنوع صراحةً:** استنتاج SW-02 من SW-01 أو SW-03 أو §28.4 أو أي عمل غير مرتبط.
- **غير مُنفَّذ / غير مُصلَح / غير مُجتاز:** SW-02 **مش** implemented/fixed/passed — هو **مُغلَق صراحةً
  كـ UNKNOWN** فقط.
- **P0:** `BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION` (كما هو، بلا تضعيف).
- **Stage 2/Stage 3 كود:** **0 تغيير** خلال هذه المهمة (`bot/polling.py`/`bot/db.py`/`bot/app.py` = 0).
- **§28.4:** **غير مُنفَّذ** (مفيش `poison_acknowledged`/`ack_offset_*`/`acknowledgment_overrides`).
- **Autopush:** INACTIVE (أتمتة مستقلة، غير مربوطة بـ runtime التطبيق، وغير مُنشَّطة).
- **مفيش poller/worker/DB owner موازي جديد.**
- **التغييرات غير المُودَعة = 3 بالظبط:** `.agent/PROGRESS.md`، `bot/handlers.py`،
  `tests/test_stage2_high_ack_blocking_fix.py`. HEAD `907b20d` كما هو.

---

# PROGRESS — OHB2-UNSUPPORTED-FILE-SAFE-REJECTION (رفض المرفقات غير المدعومة)

## Goal
تنفيذ الخيار المعتمد B: رفض مرفقات/وسائط تيليجرام غير المدعومة برسالة عربية واحدة واضحة،
**بدون** أي تنزيل/حفظ/رفع/طابور/برومت/إنشاء شات. **ممنوع** تنفيذ رفع ملفات (Agent Server).

## Acceptance criteria
1. كل نوع مرفق (مستند/صورة/صوت/فيديو/فويس/فيديو نوت/أنيميشن/ملصق) يترفض برد عربي واحد.
2. مفيش تنزيل (`get_file`/download)، مفيش حفظ محلي، مفيش رفع، مفيش صندوق/طلب إنشاء.
3. مفيش نداء OpenHands، مفيش شات جديد، مفيش وصول لمسار البرومت.
4. النص والأوامر زي ما هي. 5. فشل الرد = فشل مُسجّل (مش نجاح كاذب).
6. مفيش اعتماديات/جدول/worker/عميل جديد. 7. tests + pyflakes + bandit + node تعدّي.

## Plan (done)
1. `bot/handlers.py`: `UNSUPPORTED_ATTACHMENT_TEXT` + `handle_unsupported_attachment`
   (حارس تفويض ⇒ رد واحد ⇒ `mark_explicitly_ignored`؛ فشل الرد ⇒ `record_update_failure` + raise).
2. `bot/app.py`: `UNSUPPORTED_ATTACHMENT_FILTER` صريح + تسجيل `MessageHandler` بعد `handle_text`.
3. `tests/test_unsupported_attachment_rejection.py` — 17 اختبار انحدار (تطبيق حقيقي + process_update).
4. توثيق مقتصر: README + PROGRESS.

## Results (verified)
- `.venv/bin/python -m pytest tests/test_unsupported_attachment_rejection.py -q` ⇒ **17 passed**.
- `.venv/bin/python -m pytest -q` ⇒ **2472 passed**، 72 warnings (~115s) — الأساس 2455 + 17.
- `node --test tests/frontend/*.test.js` ⇒ **219 pass / 0 fail**.
- `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `.venv/bin/python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ exit 0 (High 0).
- إثبات الطفرة: حذف تسجيل المعالج ⇒ المرفق ما يترفضش (مفيش رد) ⇒ الاختبارات حاجز فعلي.
- الملفات المعدّلة: `bot/app.py`، `bot/handlers.py`، `README.md`، `.agent/PROGRESS.md`،
  `tests/test_unsupported_attachment_rejection.py` (جديد). **مفيش** commit/push/PR.

## Assumptions / decisions
- الفلتر **صريح** (مش `filters.ATTACHMENT`) عن قصد ⇒ ما يشملش Location/Contact/Poll/Dice/Game/
  Payment/Story (مش ملفات)، فمفيش رفض زائف لرسالة مالهاش ملف.
- `handle_unsupported_attachment` و`handle_text` في نفس المجموعة (0) ⇒ PTB ينفّذ واحد بس ⇒
  مفيش ازدواج رد ولا وقوع للمرفق في مسار البرومت.
- نجاح الرد ⇒ `explicitly_ignored` (مفيش نية دائمة)، مثل باقي مسارات القراءة/التنقّل.
- خيار C (رفع آمن) لسه **مؤجّل** — مش منفَّذ ولا معتمد هنا.

---

# PROGRESS — OHB2-PHASE1E: full product-quality + security completion + CI review (Phase 1)

## Goal
Final engineering-quality and security-completion pass over Phase 1A–1D (persistent Mini App
sessions, conversation export + full reply copy, inbox filter/archive/delete, creation-job
reconciliation). Fix real findings, extend CI to cover them, keep every finished piece working.

## Acceptance criteria
1. No known dependency vulnerabilities (`pip-audit -r requirements-dev.txt` = clean) with the
   runtime still working (full pytest + a live uvicorn smoke test pass).
2. Static analysis covers ALL first-party modules (pyflakes on bot/ automation/ tools/ main.py tests/),
   and CI enforces it; a regression test guards the CI config.
3. SAST (bandit) runs in CI at high severity; the only high finding (B613 bidi) is documented as
   intentional (Arabic comments), not silently suppressed repo-wide.
4. Docs no longer contradict the code: DELETE does real remote OpenHands deletion (MINI_APP.md,
   DEPLOY_KATABUMP.md, and stale code docstrings).
5. Full `python -m pytest -q`, `node --test tests/frontend/*.test.js`, pyflakes, pip-audit, bandit
   all pass on the pinned versions (fresh-venv verified).

## Plan (done)
- requirements.txt: starlette 0.41.3 -> 1.3.1 (clears 8 advisories; 1.3.1 is the minimal fix).
- requirements-dev.txt: pytest 8.4.2 -> 9.0.3 (PYSEC-2026-1845), pytest-asyncio 1.1.0 -> 1.3.0
  (1.1.0 pins pytest<9), add pip-audit==2.10.1 + bandit==1.9.4.
- .github/workflows/ci.yml: widen pyflakes scope; add pip-audit + bandit steps.
- AGENTS.md §1, README.md, docs/REGRESSION_GATE.md, docs/OPERATIONS_RUNBOOK.md: document new commands.
- docs/MINI_APP.md, docs/DEPLOY_KATABUMP.md, bot/web/app.py, bot/keyboards.py: fix local-only DELETE claims.
- tests/test_ci_workflow_security.py: 9 tests guarding CI triggers, least-privilege, coverage,
  no production side effects, exact runtime pins.

## Baseline vs now
- Python: 1839 passed -> 1848 passed, 0 failed.
- Frontend: 206 passed -> 206 passed.
- pyflakes bot/ main.py tests/: clean -> clean (now covers automation/ tools/ too).
- pip-audit: 14 advisories (starlette 0.41.3) -> No known vulnerabilities found.
- bandit -lll -s B613 on bot/ main.py: 0 high -> 0 high.

## Assumptions / decisions
- Bumped starlette/pytest only because the advisories are the proven cause of the audit finding,
  and the bumps were verified (1839->1848 tests, live uvicorn smoke, fresh venv) — AGENTS.md §4.
- The Katabump deploy doc still needs `starlette==1.3.1` to be uploaded (it ships requirements.txt).

# PROGRESS — OHB2 overall-audit remediation (WP1–WP6)

## Goal
Remediate the six findings from the OHB2 overall audit, on top of origin/main @ c1aef66
(tree 2a97b15f…). Do not break working behaviour; smallest safe change; verified truth.

## Acceptance criteria
1. WP1 — a Mini App prompt whose POST returns after a local delete cannot resurrect the
   deleted conversation (no tombstone clear, no outbox row, honest 409).
2. WP2 — autopush never forwards `GIT_SSL_NO_VERIFY` to child git (TLS verification kept).
3. WP3 — the rate limiter enforces each window independently (minute vs hour).
4. WP4 — tombstone filtering fails closed on a DB read error (no unfiltered list).
5. WP5 — the bot and Mini App list paths follow `next_page_id` with a bound and report
   truncation, so conversations past the first page stay reachable.
6. WP6 — docs stop claiming "no data loss if the SQLite file is deleted" and stop claiming
   the bot keeps running when the startup integrity check fails.
7. Full `python -m pytest -q` and `node --test tests/frontend/*.test.js` pass; pyflakes clean.

Out of scope: unrelated refactors, dependency/version changes, main-branch pushes.

## Plan (all done)
- WP1 `bot/db.py::add_or_group_outbox` — reject `client_ref` enqueues on a tombstoned
  conversation; Mini App `send_prompt` uses `reengage=False` and raises 409 on rejection.
- WP2 `automation/autopush/main.py` — drop `GIT_SSL_NO_VERIFY` from the allowlist and strip
  denied keys in `_child_env()`.
- WP3 `bot/web/ratelimit.py` — per-window independent counting.
- WP4 `bot/handlers.py` + `bot/web/services.py` `_without_deleted` — return `[]` on error.
- WP5 `bot/openhands_client.py::collect_conversations` + list paths — follow `next_page_id`
  (max 20 pages) and surface `truncated`.
- WP6 `docs/DEPLOY_KATABUMP.md`, `docs/OPERATIONS_RUNBOOK.md` — correct the false claims.

## Baseline vs now
- Python: 1538 passed (baseline) → 1570 passed, 0 failed.
- Frontend: 143 passed → 143 passed.
- pyflakes `bot/ main.py tests/`: clean → clean.

## Assumptions / decisions
- Working on branch `agent/ohb2-audit-remediation` (AGENTS.md §6: push only agent/*).
- Mini App prompt path is treated as NOT an explicit re-engagement (re-watch goes through
  `watch`), so any prompt for a tombstoned conversation is refused.
- Bounded pagination cap = 20 pages (no unbounded loop if the server repeats `next_page_id`).

## Known issues
- None open. WP6 RUNBOOK §4 manual copy/restore text is accurate and left as-is.

## Branch and commits
- Branch: `agent/ohb2-audit-remediation`
- Commit: `b1dd979` — fix: remediate OHB2 audit findings (WP1-WP6)
- Pushed to origin; CI runs only on push/PR to main, so CI was verified locally with the
  exact workflow commands (pytest, node --test, pyflakes) — all green.

## Working commands
- Install: `pip install -r requirements-dev.txt`
- Test: `python -m pytest -q` ; `node --test tests/frontend/*.test.js`
- Lint: `python -m pyflakes bot/ main.py tests/`

## Phase 5 — Operational readiness audit (OHB2-PHASE5-OPERATIONAL-READINESS-AUDIT-AND-VERIFICATION)

Acceptance criteria: audit operational readiness (config, persistence, runtime, security,
hosting compatibility); resolve the open Phase-4 review notes; keep the full suite green;
make the smallest safe change only.

### Resolved from Phase 4 review
- P2-01 + P3-01: `bot/openhands_client.py::collect_conversations` now sorts merged pages by
  `updated_at` (desc) and de-duplicates by conversation id; fixed the misleading handler
  comment; added tests (unsorted pages + duplicate ids).
- P2-02: corrected the re-engagement description in `docs/MINI_APP.md`.
- P3-02: added fail-closed **then recovery** tests for both the bot list
  (`tests/test_handlers.py`) and the Mini App list (`tests/test_conversation_deletion.py`).

### Audit findings (Phase 2)
- P3-03: `MINI_APP_TRUSTED_PROXIES` was validated by `bot/config.py` and honoured by
  `bot/web/clientip.py` but was **missing** from `.env.example` and the `docs/MINI_APP.md`
  env block. Documented in both (behaviour unchanged; default stays fail-closed).

### Readiness notes
- Persistence: single SQLite file at `DB_PATH` with WAL + `busy_timeout=5000`; integrity is
  checked before polling (`Database.run_startup_maintenance`). No durable volume is documented
  for the free tier ⇒ **data-loss risk (H1 UNVERIFIED)** — see `docs/ZERO_TOUCH_STARTUP.md` §5b.
- Runtime: one process (bot polling + optional in-process Mini App ASGI); no `exec`, no second
  worker, no backup/SFTP/paramiko in runtime.
- Security: server-side initData verification, opaque in-memory sessions, Origin checks,
  body-size caps, per-IP/per-session rate limits, durable delete tombstone.
- CI: workflow `CI` runs `pyflakes` + `pytest` (3.11 & 3.13) and Node frontend tests; it runs
  only on push/PR to `main`, so on this branch it is verified locally with the exact commands.

### Phase 5 verification
- `python -m pyflakes bot/ main.py tests/` → clean (exit 0).
- `python -m pytest -q` → 1576 passed (in a venv; see note below).
- `node --test tests/frontend/*.test.js` → 143 passed.
- Focused: 431 passed (client, handlers, deletion, resurrection, config, bootstrap, ratelimit, authz, db).
- Note: `tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` fails
  when run against the sandbox's user-site packages (the subprocess is given a synthetic `HOME`
  and `PATH=/usr/bin:/bin`, so user-site deps are invisible). Proven environmental, not a code
  defect: with the same deps visible on the child's `PYTHONPATH`, `import main` returns 0, and
  the whole suite is green inside `.venv` (as CI installs into a normal site-packages).

### Branch and commits
- Branch: `agent/ohb2-audit-remediation` (push only agent/* per AGENTS.md §6).

## Phase 6 — Hosting compatibility & deployment plan (OHB2-PHASE6-HOSTING-COMPATIBILITY-AND-DEPLOYMENT-PLAN)

Acceptance criteria (testable):
1. Actual repo state established (branch/HEAD/clean tree/refs/merge-base) without fetch/switch.
2. Phase-5 follow-up commit `c41a57c` reviewed (ordering, dedup, cursor/truncation, tombstone
   filtering, recovery tests, trusted-proxies docs) — with a verdict.
3. Hosting requirements derived from real code (cited files/symbols), no invented config.
4. Provider comparison grounded in current official docs; unknowns labelled.
5. ≥1 technically suitable hosting recommendation justified, or its absence explained.
6. Explicit SQLite persistence contract (path, WAL, owner, restart/redeploy, lost state).
7. H1 stays UNVERIFIED unless real hosting evidence proves it.
8. Documentation-only deployment runbook (no execution).
9. Precise H1 evidence checklist.
10. All local verification reported honestly; independent-review status disclosed.
Out of scope: any code/config change, deployment, Git write, production access.

Plan (steps): (1) state+refs, (2) review c41a57c + focused/full tests, (3) requirements extraction,
(4) official provider research, (5) persistence contract, (6) write `docs/OHB2_PHASE6_HOSTING_AND_DEPLOYMENT_PLAN.md`,
(7) report.

Result: DONE (code-level review + documentation). H1 remains UNVERIFIED (no hosting evidence).
Independent review: BLOCKED (no local reviewer session; contacting production is forbidden).
Artifact: `docs/OHB2_PHASE6_HOSTING_AND_DEPLOYMENT_PLAN.md` (documentation only, uncommitted).

## Phase 6b — Katabump preflight & H1 validation (OHB2-KATABUMP-PREFLIGHT-AND-H1-VALIDATION)

Acceptance criteria (testable):
1. Current Katabump official docs reviewed (docs.katabump.com + katabump.com/terms), each claim
   cited with URL + date + confidence.
2. Katabump compatibility assessed against real OpenHandBot requirements (PASS/CONDITIONAL/FAIL/UNKNOWN).
3. Renewal + permanent-deletion risk assessed explicitly; no Backup/snapshot workaround proposed.
4. A safe, isolated SQLite canary procedure documented (no OpenHandBot config/services).
5. No deployment, no production polling, no provider infra created, no secrets.
6. H1 remains UNVERIFIED (docs are not proof of mounted-volume persistence).
7. Only `docs/OHB2_KATABUMP_H1_VALIDATION.md` created; no code/config/script edits.
Out of scope: running the canary, creating a Katabump account/server, any Git write.

Result: DONE (documentation only). H1 = UNVERIFIED. Katabump = provisional candidate.

## Phase 6c — Katabump isolated SQLite canary package (OHB2-KATABUMP-ISOLATED-SQLITE-CANARY-PACKAGE)

Acceptance criteria (testable):
1. Package independent of OpenHandBot runtime (stdlib only; no app imports/env/.env).
2. No application code or configuration changed.
3. No production service accessed; no network in the canary.
4. Local canary checks pass (write/read/inspect + guardrails).
5. Instructions distinguish process restart vs server restart vs redeployment.
6. No automatic deletion or overwrite of existing data.
7. No provider account/server created by this task.
8. H1 remains UNVERIFIED until actual provider tests pass.

Result: DONE (package + docs only). Created `tools/katabump-sqlite-canary/{canary.py,README.md,requirements.txt}`.
Local tests: write/read/inspect OK (WAL confirmed, markers persist, 2nd process reads); guardrails OK
(relative path, repo-local path, bot_state.sqlite3, missing parent, existing DB w/o --confirm-overwrite,
missing DB ⇒ non-zero; no --db ⇒ exit 2); socket-blocked write/read ⇒ no network.
H1 = UNVERIFIED. Autopush INACTIVE. No Git write.

## Phase 7 — Final release gate (OHB2-PHASE7-FINAL-RELEASE-GATE)

Acceptance criteria (testable):
1. Repo identity/branch/HEAD/upstream/tree recorded; baseline vs origin/main established read-only.
2. Full release-readiness audit of the app (architecture, handlers, Mini App, OpenHands client, DB,
   workers, deletion lifecycle, security, RTL/a11y, deps, docs, tests) with severities.
3. All documented checks run; exact commands + exit codes + counts recorded; blockers classified.
4. Only clear in-scope defects fixed, each with a regression test; full suite re-run.

5. Independent-review package prepared (baseline/candidate hashes, diff, evidence, risks).
6. Final decision (PASS/PASS_WITH_NOTES/BLOCKED/FAIL) + Phase 8 recommendation.
Out of scope: deploy, publish, merge, push, PR, Telegram/OpenHands production calls, autopush,
Backup, architecture change, Enzonic Backups/Reinstall/Delete/Egg-switch.
Constraints: Enzonic canary = SKIPPED/UNVERIFIED (persistent SQLite across container recreation
unverified); autopush DISABLED/INACTIVE; preserve unrelated changes/protected paths.

Result: PASS_WITH_NOTES. Baseline = origin/main c1aef66 (tree == ac35877, the branch merged by PR #4);
candidate = HEAD c41a57c (3 commits ahead, linear). Audited: lifecycle (main.py/bootstrap/app/web),
handlers, Mini App auth/ownership/CSRF/CORS, OpenHands client, DB schema/WAL/tombstones/deletion,
workers/recovery, security invariants, RTL/a11y, deps, docs. No Backup in operational code.
Verification (local, .venv py3.13): pyflakes exit 0; pytest 1576 passed / 0 skipped; node 143 pass;
high-risk subset 335 passed; compileall OK; no TODO/bare-except/hardcoded-secret. No code fixed
(no P0/P1 found). No Git write; tree unchanged except this file. Enzonic canary = SKIPPED/UNVERIFIED.
Phase 8: NOT_ELIGIBLE until H1 (SQLite persistence across container recreation) is verified.

## Phase 8 — Enzonic controlled-deployment PREFLIGHT (OHB2-PHASE8-ENZONIC-CONTROLLED-DEPLOYMENT-PREFLIGHT)

Acceptance criteria (testable):
1. Baseline re-verified (repo/branch/HEAD/upstream/tree) without fetch or branch change.
2. Enzonic compatibility assessed (esp. Python 3.14) with real evidence, not provider claims.
3. Exact deployment config documented (env names only, files, startup cmd, DB path, WAL, single-instance).
4. Personal single-user risk assessment incl. what SQLite holds and what is lost if it disappears.
5. Local checks run (py + frontend + static + compile + manifest/config + py3.14) with real output.
6. Autopush DISABLED/INACTIVE and no Backup subsystem; H1 recorded SKIPPED/UNVERIFIED.
7. Final preflight report + ordered manual procedure + recommendation; NO deployment performed.

Result: DONE (preflight only, docs only). Python 3.14.9 installed locally via uv and verified:
pytest 1576 passed / 0 skipped, pyflakes 0, compileall 0 (also green on repo venv 3.13); node 143 pass;
deploy-manifest/config/bootstrap/zero-touch/security subset 86 passed. Peak import RSS ~57 MiB,
site-packages ~47 MB. WAL+busy_timeout OK on nested abs path; parent dir auto-created (bootstrap READY).
Key blocker found: Enzonic default `python3 app.py` fails (no root app.py) ⇒ set `sh start.sh`/`python3 main.py`.
H1 = SKIPPED/UNVERIFIED. Autopush INACTIVE. No Backup. No Git write; no upload/deploy. Doc:
`docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md`. Recommendation: PREFLIGHT_READY_WITH_RISKS.

## Phase 8 — Enzonic PRODUCTION deployment (OHB2-PHASE8-ENZONIC-PRODUCTION-DEPLOYMENT)

Result: BLOCKED at the server-side step (environment lacks Enzonic panel/SFTP credentials and the
app secrets TELEGRAM_BOT_TOKEN / ALLOWED_TELEGRAM_ID). Per policy: did not guess, did not request
secrets in chat, did not perform account recovery. No file uploaded, no server configured, no
process started, no Telegram/OpenHands production call.
Pre-deployment work DONE and verified:
- HEAD == candidate c41a57ca30558289918cb6883a2872d0826fbfee; runtime files identical to that commit.
- Local: pyflakes 0; pytest 1576 passed/0 skipped; node 143 pass; compileall 0.
- Verified exact runtime bundle built from tracked tree at HEAD (36 entries, zero forbidden files):
  main.py, start.sh, requirements.txt, README.md, full bot/ incl. bot/web/static/.
- Bundle self-sufficient: extracted ZIP, repo off sys.path → import main OK, bootstrap READY,
  DB healthy, journal_mode=wal, busy_timeout=5000, parent dir auto-created; single-instance proven.
- Bundle artifacts (outside repo): /workspace/ohb2-phase8-enzonic-deployment/
  ohb2-runtime-c41a57ca3055.zip (sha256 d85ae1840fb9e05995d8dd2625ccfd2e318261d7f1bc9c67652689fb056cc676),
  CHECKSUMS.sha256, DEPLOYMENT-RUNBOOK.md.
H1 = SKIPPED/UNVERIFIED. Autopush INACTIVE. No Backup. No Git write.

## Publish approved candidate to origin/main (OHB2-PUBLISH-APPROVED-CANDIDATE-TO-GITHUB-MAIN)

Result: STOPPED — not published. Gate failure: candidate is NOT a fast-forward of origin/main.
Evidence (read-only, after `git fetch --prune origin`):
- origin/main = c1aef66c5838f2216fef9ba4c096a73dbfaea374 (unchanged from historical value).
- candidate HEAD = c41a57ca30558289918cb6883a2872d0826fbfee (branch agent/ohb2-audit-remediation).
- merge-base(HEAD, origin/main) = ac358775edc23bdc38e428430776eaccba8b92eb.
- `git merge-base --is-ancestor origin/main HEAD` -> NO  ⇒ not a fast-forward.
- origin/main has 1 commit the candidate lacks: c1aef66 (merge of PR #4 from openhands-workspace-...).
- candidate has 3 commits origin/main lacks: b1dd979, 0e2ab56, c41a57c.
- tree(c1aef66) == tree(ac35877)  ⇒ divergence is TOPOLOGY ONLY (no content conflict expected).
- `git push --dry-run origin HEAD:main` would be rejected (non-fast-forward); also hit a password
  prompt (interactive credential path), so it was not used.
Per the task STOP condition: did NOT rebase/reset/merge/overwrite; did NOT push. No PR, no deploy.
Verification still run (read-only): pyflakes 0; compileall 0; pytest 1576 passed; node 143 pass.
Gates: no .env / no *.sqlite3 tracked; no operational Backup; autopush INACTIVE; user work preserved
(.agent/PROGRESS.md, docs/* untracked, tools/, .openhands/) — nothing staged or committed.
Safest next step (needs explicit user approval): rebase the 3 candidate commits onto origin/main
(`git rebase origin/main`) then push FF-only; expected clean because the trees are identical.

## Rebase and publish to origin/main (OHB2-REBASE-AND-PUBLISH-TO-GITHUB-MAIN)

Result: COMPLETE — published and independently verified.
- Original candidate HEAD: c41a57ca30558289918cb6883a2872d0826fbfee.
- Rebased HEAD: 4468eab833c510a34be6833d8399f290f395e6f8 (branch agent/ohb2-audit-remediation).
- origin/main: c1aef66c5838f2216fef9ba4c096a73dbfaea374 -> 4468eab833c510a34be6833d8399f290f395e6f8 (fast-forward).
- Rebased commits: b1dd979->b372c12, 0e2ab56->705464f, c41a57c->4468eab (order preserved, no conflicts).
- tree(rebased HEAD) == tree(old candidate c41a57c) => content fully preserved; only topology changed.
- Rebase used --autostash so my uncommitted .agent/PROGRESS.md notes were reapplied uncommitted (NOT published).
- Verification on rebased tree: pyflakes 0; compileall 0; pytest 1576 passed; node 143 pass.
- Gates: no .env/sqlite/wal/shm/pyc/venv/credentials in published tree (155 files); no operational Backup;
  autopush INACTIVE; untracked docs/* and tools/ NOT published.
- Independent check via GitHub API: remote main commit 4468eab, tree f0bf1617... == local HEAD tree.
- Auth: non-interactive GitHub HTTPS with ephemeral credential helper from GITHUB_TOKEN (no persistence).

## TASK: OHB2-TELEGRAM-MINI-APP-ACTIVATION-AND-REMOTE-OPENHANDS-DELETION
Branch: agent/ohb2-miniapp-remote-delete (from 4468eab = origin/main).

### Acceptance criteria (testable)
A1. index.html loads the official Telegram WebApp SDK so `Telegram.WebApp` exists inside the Mini App (current: SDK missing ⇒ initData empty ⇒ "افتح من جوه تيليجرام").
A2. /app + menu show a real `web_app` button when config valid; when invalid, ordinary commands keep working and a non-secret diagnostic explains why (ConfigError message via bootstrap/health), not a silent generic "unavailable".
A3. MINI_APP_URL rejects credentials, fragments, query, and non-https; ASGI routes reachable (already mounted); static assets load.
A4. initData validated server-side (already correct); ownership/ALLOWED_TELEGRAM_ID enforced.
B1. Delete removes the conversation from OpenHands via the verified endpoint `DELETE /api/v1/app-conversations/{conversation_id}` (Bearer), then finalizes local deletion. Confirmed remote success required before reporting success.
B2. Confirmation text explains remote deletion; Cancel changes nothing.
B3. Ownership enforced server-side; other users cannot delete.
B4. Durable deletion-in-progress marker; idempotent across retries/duplicate callbacks/restarts/timeouts.
B5. Timeout/lost response ⇒ uncertain outcome, NOT success; reconcile (verify absence) before deciding.
B6. Explicit handling of 401/403/404/429/5xx/malformed; no silent local-only fallback; no false success.
B7. No resurrection after success (tombstone already blocks).
Out of scope: Enzonic deployment, GitHub push/PR, production calls, Autopush, Backup.

### Phase 1 root causes (evidence)
- /app unavailable: handlers.app_command returns MINI_APP_UNAVAILABLE when `config.mini_app_url` is empty; MINI_APP_ENABLED defaults 0 ⇒ feature off by default. Not a bug in the handler; it is an activation/config gap.
- REAL frontend bug: bot/web/static/index.html never loads https://telegram.org/js/telegram-web-app.js, so window.Telegram.WebApp is undefined in real Telegram; app.js `tg` is null ⇒ initData "" ⇒ 401 "افتح من جوه تيليجرام". The whole flow cannot work.
- Deletion: bot/handlers.py delete_conversation_confirm + bot/web/services.py delete_conversation call db.delete_conversation (local only). openhands_client has NO delete method. Local-only by design.
- Tombstone + is_deleted guards block resurrection (kept).
- Verified API (Phase 3 gate PASS): live OpenAPI v1.79.0 has DELETE /api/v1/app-conversations/{conversation_id}; auth X-Access-Token (Bearer works; app uses Authorization: Bearer); 200 {"success":true}; 404 not found; 422 validation. Confirmed implemented in OpenHands source (deleteCloudConversation + official test conversation-delete.test.ts).

### Plan
1. index.html: add Telegram WebApp SDK script (before app.js, no defer issues).
2. Bootstrap diagnostics: surface Mini App config state (enabled/configured) without secrets.
3. Client: add delete_conversation(conversation_id) + get_conversation_status.
4. db: add deletion state machine (deleting/uncertain) columns + tombstone on delete start.
5. Mini App service + route: remote-first deletion with confirmations.
6. Bot handler: remote-first deletion.
7. Frontend: update delete UX + messages.
8. Tests: mini app + remote deletion; update existing local-only tests.
9. Full verification + docs.

### Phase 4 implementation — DONE (branch agent/ohb2-miniapp-remote-delete)
- A1: index.html loads telegram-web-app.js before /mini/app.js; CSP already allows telegram.org.
- A2: /app + menu button gated by MINI_APP_ENABLED AND valid MINI_APP_URL; non-secret diagnostic
  (_mini_app_diagnostic) when unavailable; ordinary commands unaffected.
- A3: MINI_APP_URL now rejects userinfo/fragment/query (config.py), https-only + public host.
- B1-B7: bot/deletion.py = single shared orchestration (bot + Mini App).
  - client.delete_conversation → DELETE /app-conversations/{id}, success only on {"success": true}.
  - client.conversation_exists → GET ?ids= for reconciliation.
  - db: deleted_conversations.remote_state/remote_updated_at (+migration), states
    deleting/uncertain/confirmed, begin_remote_deletion (durable pre-call marker),
    list_pending_remote_deletions, clear_remote_deletion; delete_conversation(remote_confirmed=).
  - Outcomes: 200/404 ⇒ confirmed+local delete; 401/403/422 ⇒ definite failure (no local delete);
    429/5xx/timeout/malformed ⇒ verify existence (absent⇒success, present⇒failure, unknown⇒pending 503).
  - Startup reconcile (bot/app.py _post_init) finalizes/undoes pending deletions; survives restart.
  - No resurrection (tombstone written before remote call); idempotent repeated delete.
- Frontend: delete confirm/success text says "from OpenHands"; retryable on failure.
- Docs: README, docs/MINI_APP.md, docs/API_NOTES.md updated.
- Tests added: tests/test_remote_deletion.py (17), client delete tests (5),
  miniapp activation tests (4), frontend remote-delete UX (2); existing local-only tests updated.
- VERIFIED: pytest 1602 passed; node --test 145 pass/0 fail; pyflakes 0; compileall 0.

## OHB2-REMOTE-DELETE-404-SEMANTICS — DONE (branch agent/ohb2-miniapp-remote-delete)

Goal: 404 من `DELETE /app-conversations/{id}` **مبهم** (غياب أو فشل خدمة داخلي) ⇒ ممنوع
اعتباره حذفًا مؤكّدًا. لازم يمرّ بتسوية التحقق من الوجود.

Acceptance criteria (كلها متحققة):
1. 404 مش نجاح تلقائي. 2. مدعوم بسلوك upstream موثّق. 3. المبهم يفضل pending/uncertain.
4. الوجود المؤكّد مايؤدّيش لحذف محلي. 5. المعمارية/الضمانات سليمة. 6. كل الاختبارات/الفحوص تمر.
7. المراجعة المستقلة معلّقة (مفيش backend reviewer) + handoff جاهز. 8. مفيش نشر/حذف حقيقي.

Evidence (upstream, OpenHands/enterprise@main):
- `app_conversation_router.py` DELETE: 404 في حالتين — `'Conversation not found'` (مش موجود)
  و`'Failed to delete conversation'` (فشل داخلي). ⇒ 404 مش دليل حذف.
- `GET /app-conversations?ids=`: نفس جلسة الكتابة (مفيش replica)، soft-delete بيتفلتر
  (`deleted_at IS NULL`)، الكتابة commit قبل الرد ⇒ قراءة قوية.

Changes:
- bot/deletion.py: 404 اتشال من auto-success و`_is_definite_failure` استثناه؛ أضفنا
  `_establish_absence` (قراءتين متتاليتين، bounded) و`_reconcile` المشترك؛ التسوية استخدمت
  `_establish_absence`. الحالات: غايب⇒confirmed+حذف محلي، موجود⇒failed+رجوع، تعذّر⇒uncertain.
- bot/openhands_client.py, bot/web/services.py: توثيق 404 المبهم.
- tests: test_remote_deletion.py (+6 حالات 404/reconcile)، test_conversation_deletion.py
  (+4 عبر المسار الحقيقي)، test_batch_c_integration.py (تحضير حذف محلي مباشرة)،
  tests/frontend/delete.test.js (local_only→remote_deleted).
- docs: README, docs/API_NOTES.md, docs/MINI_APP.md.

VERIFIED: pytest 1612 passed; node 145/145; pyflakes 0; compileall 0; focused deletion 252 passed.
NOT VERIFIED: live behavior against real OpenHands (no real API calls). Independent review pending.
No commit/push/PR/deploy/real deletion.

## OHB2-PHASE1A-PERSISTENT-MINIAPP-SESSIONS — IN PROGRESS (branch agent/ohb2-phase1a-persistent-sessions)

Goal: جلسات Telegram Mini App **دائمة** تنجو من إعادة تشغيل العملية/الخدمة، **بدون** إضعاف
أي ضمان مصادقة/تفويض/جلسة، وبدون كسر المعمارية (نفس مالك العملية/اتصال SQLite الواحد).

Acceptance criteria:
1. جلسة صالحة تفضل تصادق بعد إعادة بناء الخدمة/القاعدة (مثبت باختبار).
2. الانتهاء (TTL) والإلغاء (logout/رفض مستخدم) يفضلوا فعّالين بعد إعادة التشغيل.
3. الأمان ما اتضعّفش: توكن عشوائي opaque؛ القاعدة تخزّن **هاش SHA-256** بس (مفيش توكن خام)؛
   كوكي HttpOnly/Secure/SameSite=Strict؛ ملكية المستخدم مفروضة؛ فشل مغلق عند أي خطأ؛ مفيش تسجيل أسرار.
4. المعمارية محفوظة: نفس كائن Database/الاتصال الواحد؛ مفيش worker أو مخزن خارجي أو اتصال جديد.
5. الترحيل إضافي وغير مدمّر (CREATE TABLE IF NOT EXISTS) للقواعد القديمة.
6. كل الفحوص تمر: pytest كامل، pyflakes، node (بدون انخفاض عن baseline 1692).
7. مراجعة مستقلة معلّقة (مفيش backend reviewer متاح) + handoff جاهز.
8. مفيش نشر/دمج/force-push.

Out of scope: تغيير TTL الافتراضي أو خصائص الكوكي، إضافة تبعيات، تغيير بروتوكول initData،
تغيير تصميم التفويض، أي نشر/دمج.

Plan: (1) عمود/جدول web_sessions + دوال DB. (2) SessionStore دائم (هاش + fail closed).
(3) ربط app.py + FakeDb. (4) اختبارات. (5) توثيق MINI_APP.md. (6) تحقق كامل + مراجعة.

Baseline (before): pytest 1692 passed / pyflakes 0 / node 145 pass 0 fail.
After: pytest 1721 passed / pyflakes 0 / node 145 pass 0 fail.

Done: كل الكود والاختبارات والتوثيق (اختبارات الجلسات الجديدة 29).
Next: مراجعة مستقلة على SHA محدّد، ثم تقرير.

### Independent review (2026-11-06)
Reviewer conversation `90ff1c53-...` (delegated, separate context) reviewed exact commit
`3b75954` in an isolated worktree: **VERDICT: PASS-WITH-NOTES** (no blocker/major).
Verified by the reviewer with real output: pytest 1721 passed, pyflakes 0, session suite 29 passed,
raw token absent from DB file, auth survives reconstruct, expired rejected, revoked durable, db error -> fail closed.
Findings addressed in `ad6dd84`: revoke DB failure now logged (not silent) + stale docstring fixed + test.
Nit left as-is (documented): `reset()` uses `prune_web_sessions(inf)`; no production callers.

## OHB2-PHASE1B-MINIAPP-CONVERSATION-EXPORT-AND-FULL-REPLY-COPY — IN PROGRESS

Branch: `agent/ohb2-phase1b-export-and-copy-reply` (from verified Phase 1A `8a86e25`).

Goal: إضافة قدرتين ناقصتين في الـ Mini App: (1) تصدير الشات، (2) نسخ الرد الكامل للـ assistant.

Acceptance criteria:
1. تصدير الشات يشتغل للمستخدم المصرّح له (endpoint مصادَق).
2. منع تصدير شات مستخدم تاني server-side (مفيش ثقة في هوية من العميل).
3. حجم/ذاكرة التصدير محدودة (نفس `MAX_EXPORT_BYTES`/`_read_capped`).
4. حمايات الحذف/الشواهد كما هي: مفيش تصدير/إحياء لشات محذوف محليًا.
5. نسخ الرد الكامل بلا قصّ بصري (مصدره الرد الكامل مش المعاينة).
6. فشل/رفض الحافظة يُبلّغ بصدق (مفيش نجاح كاذب) + fallback آمن.
7. العربي/RTL وWebView الموبايل مغطّيين باختبارات.
8. الاختبارات والفحوص الثابتة تمر (بلا انخفاض عن baseline: pytest 1722 / node 145 / pyflakes 0).
9. مراجعة مستقلة PASS أو PASS-WITH-NOTES بدون Critical/High.
10. الـ diff النهائي فيه تغييرات المهمة بس.

Out of scope: Inbox archive/delete/filter، creation-job reconciliation UI، تغيير دلالات الحذف البعيد،
أي Backup، Autopush، نشر/دمج.

Baseline (before): pytest 1722 passed / pyflakes 0 / compileall 0 / node 145 pass 0 fail.

Plan:
1. Backend: `MiniAppService.export_conversation` (تفويض ملكية ⇒ قراءة محدودة ⇒ حدود حجم ⇒ اسم ملف آمن).
2. Backend: `MiniAppService.get_full_reply` (الرد الكامل + علامة القصّ).
3. Routes: `GET .../conversations/{id}/export` (مصادَق، غير مُغيّر للحالة) + `GET .../conversations/{id}/reply`.
4. Frontend: وحدة `export.js` مشتركة (اسم ملف آمن + منطق النسخ + رسائل) تُختبر في Node.
5. Frontend: `app.js` — زر تصدير + زر «نسخ الرد الكامل» مع Clipboard API + fallback + feedback صادق.
6. Tests: backend export/reply + frontend copy/export.
7. Docs: `docs/MINI_APP.md` (تصدير + نسخ كامل).

### Phase 1B — تم (مبدئيًا)
- Backend: `MiniAppService.export_conversation` (تفويض ⇒ شاهد حذف ⇒ تنزيل محدود) و`get_full_reply`.
- Routes: `GET /api/v1/conversations/{id}/export` و`/reply` (مصادَقة، read-only).
- Frontend: `copy.js` + `export.js` (وحدات مشتركة)، أزرار «نسخ الرد الكامل» و«تصدير الشات» في `app.js`.
- Tests: `tests/test_miniapp_export_reply.py` (23)، `tests/frontend/copy.test.js` (8)،
  `tests/frontend/export.test.js` (6)، `tests/frontend/export_copy_ui.test.js` (7).
- Docs: `docs/MINI_APP.md` (§4 routes، §12 tests، §13ج جديد، §14 محدّث).
- Results: pytest 1745 passed (baseline 1722) / node 166 pass 0 fail (baseline 145) / pyflakes 0 / compileall 0.

---

# OHB2-PHASE1C-MINIAPP-INBOX-FILTER-ARCHIVE-AND-SAFE-DELETE

## Goal
Complete the Mini App Inbox: all/unread-only filter, reversible archive, and a
restricted server-enforced permanent delete — without losing operational events,
hiding unresolved failures, or weakening delivery/reconciliation guarantees.

## Verified baseline (Phase 0)
- Repo `TM-AEM/OpenHandBot`; branch `agent/ohb2-phase1c-inbox-filter-archive-delete`
  from `30987867555386204fda587462fd72c488158689` (Phase 1B tip, descendant of Phase 1A
  `8a86e25e8cc6fe29191b08c4dca6aae90dd0d8e6`). Both are ancestors of HEAD (verified).
- Baseline green: pytest 1745 passed; node 166 pass/0 fail; pyflakes 0; compileall 0.
- Inbox data model: `notification_inbox` rows with `read_at` (read axis) and
  `delivery_status` ∈ {pending, delivered, failed} (delivery axis). Kinds: terminal,
  timeout, missing, stale_report, proactive. Retention (`_prune_inbox`) deletes only
  read, non-pending rows at soft caps. `notifier_pending.event_id` links a durable
  pending-delivery marker to an inbox row (reconciliation evidence).
- API already supports `GET /notifications?unread=1` (reuse it; do not duplicate).
- Single-owner Mini App: `_guarded` enforces an allowed Telegram session; non-owners
  cannot authenticate. No second DB/worker/scheduler.

## Acceptance criteria (testable)
1. The Mini App exposes an all / unread-only filter that changes the rendered data via
   the existing `unread=1` API, and preserves read-state, pagination and ordering.
2. Authorized users can archive and unarchive eligible notifications reversibly;
   archiving changes only visibility, never delivery/operation/read state, and is
   idempotent; archived items are excluded from the active inbox and reachable via an
   archived view.
3. Permanent deletion is server-enforced to the safe subset only (delivered + read +
   not referenced by `notifier_pending`); pending/failed/unread evidence is protected.
4. Failed DB operations never produce false success; cross-user access/mutation is
   rejected; underlying operation/outbox/delivery/reconciliation rows are untouched.
5. Full pytest + node suites, pyflakes and compileall pass (>= baseline); docs updated.
6. Independent review of the exact final SHA returns PASS or PASS-WITH-NOTES with no
   unresolved Critical/High findings.

## Plan (steps)
1. DB: additive `archived_at` column + migration; `list_inbox`/`count_inbox` archived
   param; `archive_inbox_item`/`unarchive_inbox_item`/`delete_inbox_item` (transactional,
   eligibility-checked) + DB tests.
2. Service: `list_notifications(archived=)`, `archive_notification`,
   `unarchive_notification`, `delete_notification` + API tests.
3. App routes: `POST /notifications/{id}/archive|unarchive`, `DELETE /notifications/{id}`,
   list `archived=1` param.
4. Frontend: `inbox.js` helpers (filter query, canDelete, archived), `app.js` filter +
   row actions with confirmation, `index.html` controls, `dom_stub` updates, node tests.
5. Docs (`docs/MINI_APP.md` §13b, `docs/NOTIFICATIONS.md` §9) + this file.
6. Verification: focused + full suites, pyflakes, compileall, diff self-review.
7. Independent review (separate agent-server session) of the exact final SHA.

## Assumptions / decisions
- Archive is a third axis (`archived_at`), separate from read and delivery state; it is
  reversible and never mutates delivery/operation state.
- Unread badge counts **active** (non-archived) unread items; `read_at` semantics unchanged.
- Permanent delete eligible subset = `delivery_status='delivered' AND read_at IS NOT NULL`
  AND not referenced by `notifier_pending` — i.e. no more than what retention already
  prunes, and never pending/failed/unread evidence.
- Protected from permanent delete: `pending`, `failed`, unread, and `notifier_pending`-
  referenced rows. Deletion touches only `notification_inbox`.
- Deletion requires an explicit two-step confirmation in the UI; the server re-checks.

## Out of scope
Creation-job reconciliation UI; remote conversation deletion semantics; Backup; Autopush
(remains DISABLED/INACTIVE); any second DB/worker/scheduler/external service.

## Status: DONE (implementation + local verification)

- Step 1 (DB): `archived_at` column + migration; `archived` on `InboxItem`;
  `list_inbox`/`count_inbox(archived=)`; `archive_inbox_item`/`unarchive_inbox_item`/
  `inbox_item_delete_eligibility`/`delete_inbox_item`. DONE.
- Step 2 (service): `list_notifications(archived=)`, `archive_notification`,
  `unarchive_notification`, `delete_notification` (404/409 mapping, no false success). DONE.
- Step 3 (routes): `POST /notifications/{id}/archive|unarchive`, `DELETE /notifications/{id}`,
  `GET /notifications?archived=1`. DONE.
- Step 4 (frontend): `inbox.js` (`isArchived`/`canDelete`/`filterQuery`/`emptyText`),
  `app.js` filter bar + `renderInboxRow` + two-step delete confirm, `index.html` chips,
  `styles.css`, `dom_stub.js`. DONE.
- Step 5 (docs): `docs/NOTIFICATIONS.md` (§2.7/§3/§5/§9/§11/§12) + `docs/MINI_APP.md`
  (§13b/§14). DONE.
- Step 6 (verification): pytest **1775 passed**, node **184 pass / 0 fail**, pyflakes **0**,
  compileall **0**, `git diff --check` clean. DONE.
- Step 7 (independent review of the exact final SHA): PENDING — see "Suggested next step".

## Hardening pass (spec re-audit, OHB2-PHASE1C)
Re-read the full task spec against the implementation; found and closed these gaps:
- **G1 (delete safety)**: eligibility was not kind-aware. Added `INBOX_DELETABLE_KINDS`
  allowlist `{terminal,timeout,missing,stale_report}` — unknown kinds and `proactive`
  are now protected (fail-closed). New `has_open_outbox`/`has_notifier_pending` guards
  protect a row whose conversation has an open outbox prompt or a durable
  `notifier_pending` marker. `delete_inbox_item` already re-checks inside
  `BEGIN IMMEDIATE`.
- **G2 (archive durability)**: `_prune_inbox` now exempts `archived_at IS NOT NULL`
  rows, so a deliberate archive is not silently pruned by retention.
- **G3 (frontend race)**: `loadInbox` now captures the request filter and discards a
  stale response (reloads for the current filter) — proven by a `/tmp` mutation.
- **G4 (frontend fallback)**: `canDelete` fallback is now fail-closed for unknown kinds
  (mirrors the server allowlist).
- **G5 (tests)**: added unknown/`proactive` kind, open-outbox (same/closed conv),
  `notifier_pending` (event ref + conversation), archived-prune survival,
  unarchive-prunable-again, invalid/expired session, rate-limit, cross-origin, repeat
  archive/delete, TOCTOU, migration (`archived_at`), and frontend filter-race tests.
- **Verification**: pytest **1791 passed** (+16), node **187 pass / 0 fail** (+3),
  pyflakes **0**, compileall **0**, `git diff --check` clean.
- **Gap (accepted)**: the spec's "authentication/security incident notifications" and
  "running/incomplete creation jobs" categories have no dedicated kind/table link in
  this codebase; they are covered by the fail-closed default (unknown kind ⇒ protected)
  and by the open-outbox guard. Documented as an explicit limitation, not a code gap.

### Independent review (adversarial, separate agent-server session)
- Reviewer read the real code (db/services/app/inbox + watcher/notifier/outbox) at the
  working-tree revision, ran the suites, and mutation-tested every guard.
- Verdict: **PASS-WITH-NOTES** — no Critical/High/Medium. All required guarantees
  (delivery evidence, unresolved-failure visibility, no loss of operation/reconciliation
  rows, reversible archive, two-step delete, non-destructive migration) held.
- Notes found and fixed:
  1. Filter-race guard existed only in the `.then` path; added the same guard to the
     `.catch` (network failure) path + test `F10` (mutation-verified).
  2. `canDelete` fallback read inherited prototype keys (`constructor`/`__proto__` →
     true, fail-open in the UI hint). Switched to `hasOwnProperty` + `typeof string` +
     widened `D8` (mutation-verified).
  3. `A1`/`D4` "reload" assertions were vacuous (`!== null`); now count `/notifications?`
     calls before/after (mutation-verified).
- Verification after fixes: pytest **1791 passed**, node **188 pass / 0 fail**, pyflakes
  **0**, compileall **0**, `git diff --check` clean.

### Working commands
```
.venv/bin/python -m pytest -q
node --test tests/frontend/*.test.js
.venv/bin/python -m pyflakes bot/ main.py tests/
.venv/bin/python -m compileall -q bot/ main.py
git diff --check
```

### Branch / commits
- Branch: `agent/ohb2-phase1c-inbox-filter-archive-delete` (pushed to origin).
- Commit: see `git log -1` on that branch (message `feat: Mini App inbox unread filter,
  reversible archive, and safe eligible delete`).

### Next
- Independent review (separate agent-server session) of the exact final SHA: request
  PASS / PASS-WITH-NOTES with no unresolved Critical/High findings before opening a PR.

# OHB2-PHASE1D-MINIAPP-CREATION-JOB-RECONCILIATION

## Goal
رؤية آمنة (owner-scoped) لطلبات إنشاء الشات في الـ Mini App + إجراءات تسوية يدوية
(إلغاء قبل الإرسال / تأكيد البدء للغامض) بنفس دلالات البوت، مع الحفاظ الكامل على
حدّ at-most-once ومنع أي إنشاء شات مكرّر.

## Verified baseline
- Branch `agent/ohb2-phase1c-inbox-filter-archive-delete`, HEAD `48fa7f85583b69dbb6e4b187c90c7116e45fa9eb`.
- Phase 1A `8a86e25e8cc6fe29191b08c4dca6aae90dd0d8e6` و1B `30987867555386204fda587462fd72c488158689`
  و1C موجودين في الأسلاف الفعلية (تم التحقق من ancestry الملفات والحالة).

## State machine (من `bot/db.py`)
pending/claimed (POST مابدأش، آمن للإلغاء) · starting (POST ممكن بدأ) · done (اتأكد) ·
unknown (غامض) · failed (فشل مؤكد) · discarded (اتلغى قبل الإرسال).
التحويلات: pending→claimed→starting→done/failed/unknown · pending/claimed→discarded (CAS).

## Implemented
- `bot/db.py`: `get_outbox(id, chat_id=None)` و`get_creation_job(id, chat_id=None)` مقيّدين بالمالك.
- `bot/web/services.py`: `creation_operation_list`، `reconcile_creation` (cancel/mark_sent)،
  تفريغ `_creation_dto` بحقول آمنة (`post_state`/`cancellable`/`resolvable`/`terminal`)،
  وتطبيق نطاق المالك على مسارات الـ outbox كمان.
- `bot/web/app.py`: راوتس/هاندلرز `/operations/creation/list` و`/operations/creation/reconcile`.
- الواجهة: تاب «طلبات البدء» + `bot/web/static/jobs.js` + `app.js` (عرض + تأكيد خطوتين).

## Safety guarantees
- الإلغاء **بس** pending/claimed (CAS `discard_creation_job`)؛ starting/unknown ⇒ not_confirmed
  بلا تغيير؛ نهائي ⇒ 409.
- mark_sent **بس** من unknown (CAS `set_creation_status_if_in`) ⇒ done؛ idempotent.
- التسوية مابتعملش أي شبكة ⇒ مستحيل إنشاء مكرّر؛ الغموض مايتحوّلش لحالة قابلة لإعادة POST.
- **دفاع في العمق (بعد مراجعة مستقلة)**: نطاق المالك اتضاف كمان على مستوى `bot/db.py`
  في `discard_creation_job(chat_id=...)` و`set_creation_status_if_in(chat_id=...)`
  (شرط `AND chat_id=?` جوّه الـ UPDATE والقراءة اللاحقة)؛ المسارات الداخلية من غير نطاق
  لسه شغّالة زي ما هي. mutation-tested: شيل الشرط بيفشّل اختبارات `test_db_*_owner_scoped_*`.

## Tests
- `.venv/bin/python -m pytest -q` ⇒ **1824 passed** (كان 1791).
- `node --test tests/frontend/*.test.js` ⇒ **203 pass / 0 fail** (كان 188).
- pyflakes **0**, compileall **0**, `git diff --check` clean.
- Mutation testing (M1–M6) أثبت إن اختبارات الحمايات غير تافهة (تفشل عند كسر الحرس).

## Independent review (adversarial, different model: NVIDIA Nemotron Ultra 550B)
- مراجعة مستقلة على الكود **الكامل** (مش مقتطع) — النتيجة: **NONE** (مفيش CRITICAL/HIGH/MEDIUM).
- المراجعة الأولى كانت على حزمة مقتطعة فطلّعت نتائج كاذبة؛ اتصلّحت بإعادة المراجعة على الكود الكامل.
- الثغرة الحقيقية الوحيدة اللي ظهرت (دفاع في العمق): دوال الكتابة في `db.py` كانت بمفتاح
  `job_id` بس. اتضاف نطاق المالك (`chat_id`) + اختبارات + mutation-testing.

## Branch / commits
- Branch: `agent/ohb2-phase1c-inbox-filter-archive-delete` (متدفوع لـ origin).
- Commit: `75e5b40af98d3146de7ee9725f12fc9b116435a9`
  (`feat: Mini App creation-job visibility and safe manual reconciliation (OHB2-PHASE1D)`).
- CI: workflow `CI` بيشتغل على push لـ main أو PR لـ main بس — فدفع الفرع مايشغّلش CI (متوقّع).

## Next
- فتح PR (لما المستخدم يطلب) ⇒ CI هيشتغل ويأكّد على GitHub Actions.

---

## OHB2-PHASE1D-FIX — independent-review findings (branch agent/ohb2-phase1c-inbox-filter-archive-delete)

مراجعة مستقلة (نموذج مختلف: deepseek-v4.1-flash عبر agent-server محلي) على الـ commit
`75e5b40` طلّعت HIGH واحد + MEDIUM. اتأكدت كلها تجريبيًا واتصلّحت:

- **F1 (HIGH) — إلغاء كاذب لطلب الـ POST بتاعه رجع فعلاً.** `_creation_dto` كان بيصنّف
  `pending`/`claimed` كـ `not_started`/`cancellable` **حتى لو فيه `task_id`** (دليل قاطع
  إن `start_conversation` رجع). الإلغاء كان بيحوّل شات بعيد حقيقي لـ `discarded` من غير
  تسجيل `conversation_id` ⇒ شات يتيم. الإصلاح: `_creation_post_started(job)` (task_id أو
  حالة غير قابلة للشطب) بيمنع `not_started`/`cancellable`، + حرس دفاع في العمق في
  `discard_creation_job` (`AND task_id IS NULL` + قراءة `task_id` ⇒ `not_confirmed`).
- **F2 (MEDIUM) — ادّعاء "بدأ فعلاً واتأكد" لطلب `done` من `mark_sent`** (بدون معرّف
  محادثة). jobs.js بقى يعرض رسالة أضعف ("المالك أكّد إنه بدأ") لما مفيش `conversation_id`.
- **F3 (MEDIUM) — `action` غير نصي ⇒ 500.** `(body.get("action") or "").strip()` كان
  بيرمي `AttributeError` لقيمة رقم/مصفوفة/كائن. دلوقتي `isinstance(..., str)` ⇒ 400.
- **F4 (MEDIUM) — طلب ملغي بيسدّ نفس (مستودع+نص) للأبد.** `TERMINAL` في ops.js كان ناقص
  `discarded`؛ + `add_creation_job` بقى يعمل صف جديد لو الصف الموجود `failed`/`discarded`
  (مفيش شات بعيد). **`done` مش استثناء** — نفس المعرّف ⇒ نفس الصف (at-most-once).
- **F5 (LOW) — أرقام ضخمة ⇒ 500** (`OverflowError` من SQLite). حدّ `MAX_SQLITE_INT`
  في `page`/`id` ⇒ 400.
- **F6 (LOW) — توثيق حجم الصفحة** 20 ⇒ 10 (الصحيح).

### Tests (بعد الإصلاح)
- `.venv/bin/python -m pytest -q` ⇒ **1839 passed** (كان 1830؛ +9 اختبارات انحدار F1–F5).
- `node --test tests/frontend/*.test.js` ⇒ **206 pass / 0 fail** (كان 203؛ +3).
- pyflakes **0**, compileall **0**, `git diff --check` clean.
- **Mutation testing**: كل إصلاح اتأكّد إنه غير تافه (شيل الحرس ⇒ اختبار واحد على الأقل
  بيفشل): M9/M10 (F1، طبقتين)، F3، F5، F4-backend، F2-frontend، F4-frontend.

### Safety (لسه محفوظ)
- at-most-once: مفيش أي مسار بيحوّل غموض ⇒ إعادة POST؛ الإلغاء لسه CAS على الحالة + task_id.
- الـ F4-backend بيتصرّف بس على `failed`/`discarded` (مفيش شات بعيد) — `done` بيتعامل
  idempotent زي الأول.

---

## OHB2-PHASE2A-FREE-HOSTING-QUALIFICATION — 2026-11-08 (research + docs only)

**Status:** PARTIAL/BLOCKED by Phase 1 (review=HIGH). Final classification: `NO_QUALIFIED_FREE_NO_CARD_HOST`.
- Phase 1 gate: HEAD `5b10850`; independent review `b4588fc1…` VERDICT **HIGH** (delete→500 `_wake`,
  OverflowError/AttributeError→500, LOW doc nits). Phase 1 not closed ⇒ hosting selection stopped per task §2.
- Baseline at start: working tree had pre-existing uncommitted fixes+tests (NOT mine, left untouched).
- Verified: pytest 1856 passed, pyflakes 0, frontend 206 pass/0 fail, autopush NOT running, Backup out of scope.
- Provider research dated 2026-11-08 (official pages): Katabump (free, no card, **4-day renewal→delete**, no
  inbound port) = REJECTED; Enzonic (free = **hibernating game tier**, R2-archived ⇒ ephemeral) = REJECTED;
  Northflank Sandbox Free (free, **no card**, always-on, single-instance volumes, generated HTTPS+LE TLS) =
  STRONGEST but **free-tier volume entitlement UNVERIFIED**; Render (ephemeral FS, disks paid) / Railway
  (trial→$1) / Fly (trial) / Koyeb (no free tier) / Oracle (card required) = REJECTED.
- Deliverable: `docs/OHB2_PHASE2A_FREE_HOSTING_QUALIFICATION.md`.
- No account/resource/deploy/DNS/Telegram/credential/production op performed. No commit/push.
- Next: fix review findings #1–#3 + regression tests, re-run independent review, then (if owner approves)
  an authorized Northflank canary to prove volume durability (tests T1–T8 in the doc).

---

## OHB2-PHASE2B-AUTHORIZED-HOSTING-DEPLOYMENT — 2026-11-08 (preparation only)

**Status:** `BLOCKED_PENDING_EXPLICIT_AUTHORIZATION` (+ BLOCKED_PENDING_REQUIRED_EVIDENCE). **No deployment action taken.**
- No explicit deployment authorization in the current task context (task text says a template/prior
  attempts/provider access are NOT authorization). ⇒ task's own rule: prepare only, do not deploy.
- Prerequisite gate FAILS: (2) Phase 1 not approved — review VERDICT HIGH; (3) 1×HIGH + 2×MEDIUM
  unresolved; (6) 0 CI runs for revision `5b10850` (CI only triggers on `main`); (7) working tree has
  7 modified + 4 untracked paths ⇒ not a reviewed deployable revision; (9) Phase 2A qualified **no**
  host (`NO_QUALIFIED_FREE_NO_CARD_HOST`).
- Non-destructive prep done: deployment guardrails, storage/SQLite rules, full env-var inventory
  (names only) from `bot/config.py` + autopush, secrets handling rules, safety gates, persistence
  test plan (T1–T8), rollback plan, handoff checklist.
- Deliverable: `docs/OHB2_PHASE2B_DEPLOYMENT_PREPARATION_AND_BLOCKERS.md`.
- Verified: pytest 1856 passed, pyflakes 0, frontend 206/0. No code changed by this task; no commit/push.
- Unblocks: fix review findings → clean re-review → authorize exact revision (+CI) → authorize a
  Northflank canary to prove free-tier volume durability → explicit deployment authorization.

---

## OHB2-AUD-01-08-REMEDIATION-AFTER-682DF5C-AND-INDEPENDENT-REVIEW — 2026-11-06

**Status:** DONE (AUD-01..05,07,08 code+docs remediated, reviewed, committed, pushed). AUD-06 = owner decision (outside branch scope).
- Commits: `b170bef` (fix(audit): AUD-01..08 remediation, 15 files) + `601b57b` (fix(review): README SAST scope + dead-branch test, 3 files). Pushed to `origin/agent/ohb2-phase1c-inbox-filter-archive-delete` (601b57b == remote).
- Independent review (agent-server deepseek-v4.1-flash, detached worktree at the exact SHA): first pass PASS-WITH-NOTES on `b170bef` (HIGH: AUD-06 not addressed; MEDIUM: README bandit scope stale; LOW: `_page_offset` overflow branch untested). After fixes, re-review **PASS** on `601b57b`.
- AUD-01: `_wake` tolerates missing/raising `wake` (services.py); a successful remote delete never 500s on a secondary wake. Mutation-proven.
- AUD-02/03: oversized/negative ints and non-string JSON ⇒ 400 (not 500). Mutation-proven.
- AUD-04: reject `page` outside `[0, MAX_PAGE]` at API + service (no silent clamp); db validates limit/offset/page_size before SQLite binding; `page=2**62` was reproduced as `OverflowError ⇒ 500`, now 400. 5 mutations proven + `_page_offset` overflow branch now covered.
- AUD-05: rate-limit key = SHA-256(session token), never raw. Mutation-proven.
- AUD-07: bandit scope `bot/ automation/ main.py` in ci.yml; proved a high finding (B602) in `automation/` makes bandit exit 1.
- AUD-08: README.md, docs/MINI_APP.md, docs/NOTIFICATIONS.md, OPERATIONS_RUNBOOK.md, REGRESSION_GATE.md all consistent; docs-consistency test added.
- Verification: pytest **1900 passed**; pyflakes clean; bandit exit 0 (High 0); node **206/0**; pip-audit "No known vulnerabilities found".
- AUD-06 (UNRESOLVED by design): `ci.yml` triggers only on push/PR to `main`; 0 check-runs for b170bef/601b57b. AGENTS.md §6 forbids opening a PR without explicit user request. Repo is PUBLIC + unlimited free CI + precedent shows a `pull_request` from an `agent/*` branch runs CI. Options for the owner: (a) open a PR to `main` (runs CI), or (b) add the branch pattern to ci.yml triggers. Both need explicit approval; proposed, not executed.

## OHB2-OUTBOX-TOMBSTONE-TOCTOU-RACE-AUDIT-AND-REMEDIATION — 2026-11-06

**الهدف:** إغلاق ملاحظة LOW في `bot/outbox.py::_post_claimed` — هل ممكن يتبعت محتوى شات
بعد ما ياخد شاهد حذف فعّال؟

**معايير القبول (acceptance criteria):**
1. تحليل السباقات السبعة المطلوبة (tombstone قبل الحجز/بعد الحجز/أثناء الفحص/بعد الفحص
   قبل الإرسال/أثناء الإرسال/نتيجة غامضة/تعافي أو worker تاني) بالدليل من الكود.
2. لو فيه سباق إفصاح حقيقي ⇒ أصغر تصحيح آمن: فرض الشاهد عند أقوى حد قبل الإرسال الحامل
   للمحتوى، مع حماية المطالبات القديمة/المسترجَعة، وبقاء CAS/at-most-once كما هي.
3. اختبارات حتمية: (أ) شاهد قبل الحجز، (ب) شاهد بعد الحجز وقبل الإرسال، (ج) شاهد عند حد
   الفحص النهائي، (د) شاهد بعد بدء الإرسال (يُوثَّق القيد)، (هـ) مطالبة قديمة/مسترجَعة،
   (و) شات سليم لسه بيتبعت، (ز) شات تاني غير متأثّر، (ح) الملكية/التفويض كما هي، (ط) مفيش
   إعادة إرسال بعد نتيجة غامضة.
4. الاختبارات تثبت **منع النداء البعيد** و**غياب الإفصاح** (مش الحالة النهائية بس).
5. البوابات كاملة: pytest, node, pyflakes, bandit, pip-audit — كلها أخضر.
6. مراجعة مستقلة على الـ diff غير المُودَع + معالجة أي HIGH/MEDIUM، وتوثيق LOW.
7. عدم لمس الأربعة ملفات F-1 غير المُودَعة، وعدم أي كتابة git، وعدم أي نداء إنتاجي.

**حالة:** IN PROGRESS.

**النتيجة النهائية (OHB2-OUTBOX-TOMBSTONE-TOCTOU): DONE / PASS.**
- سباق حقيقي مؤكَّد (نافذة `deleting/uncertain` تسيب السجل مؤهّلًا؛ الـ CAS لوحده ماكانش كافي).
- الإصلاح: حرس شاهد (fail-closed) مرتين في `_post_claimed` — عند المدخل وفورًا قبل CAS الإرسال
  (بلا `await` بينهما) ⇒ `discarded`. الحدّ الوحيد المتبقّي: شاهد يُكتب **بعد** بدء الـ POST (خارجي، موثَّق).
- اختبارات: `tests/test_outbox_tombstone_toctou.py` (15 اختبار). إثبات الطفرة: 9 تفشل بلا الحرسين،
  و2 (الحالة 3) تفشل بحرس المدخل وحده.
- البوابات: pytest 2021 passed؛ node 206/0؛ pyflakes 0؛ bandit High 0؛ pip-audit نظيف.
- مراجعتان مستقلّتان: الأولى PASS-WITH-NOTES + HIGH (الحالة 3) أُصلح؛ الثانية PASS (تصميم/منطق)،
  بلا HIGH/MEDIUM جديدة، والحدّ in-flight موثَّق بصدق.
- لا كتابة git، لا نداءات إنتاج، Autopush غير مُفعَّل، ملفات F-1 الأربعة دون تغيير.

## OHB2-COMPLETE-REMAINING-DEFECTS-AND-INCOMPLETE-FEATURES-REMEDIATION — 2026-11-06

**الهدف:** جولة تدقيق متبقية شاملة + إصلاح كل عيب مؤكَّد داخل النطاق.

**معايير القبول:**
1. تدقيق كامل للسطح (بوت/ويب/قاعدة/أمان/واجهة/CI/مستندات) بأدلّة.
2. إغلاق/تصنيف النتائج المذكورة: outbox (sent بعد الإرسال، إشعار sandbox)، كشف الميتاداتا
   المحلية، SameSite/WebView، `_API_CSP`، متجهات التوكن في الاختبارات، مستندات قديمة/مضلّلة.
3. أصغر إصلاح صحيح لكل عيب مؤكَّد + اختبار انحدار يفشل قبل الإصلاح.
4. بوابات كاملة خضراء (pytest/node/pyflakes/bandit/pip-audit) + مصفوفة ميزات متبقية.
5. مراجعة مستقلة على الـ diff غير المُودَع + معالجة HIGH/MEDIUM.
6. عدم لمس ملفات F-1/outbox السابقة، لا كتابة git، لا نداءات إنتاج، Autopush معطّل.

**النتائج الأولية (Phase A):**
- `_API_CSP` كود ميت (معرّف، غير مستخدم) + تعليق فوقه بيوصف `_STATIC_CSP` خطأً ⇒ LOW (توضيح/إزالة).
- كشف ميتاداتا الصندوق: صف `notification_inbox` لشات محذوف بيفضل بعنوانه/نصه وبيظهر في
  `list_inbox`/`count_inbox` (واجهة إشعارات الـ Mini App) ⇒ **MEDIUM (إفصاح محتوى)**.
- المتابعات (`watched`) بتتشال على الحذف المؤكّد ⇒ مفيش كشف (بس بتفضل خلال نافذة deleting/uncertain).
- SameSite=Strict: same-origin، متّسق مع قرار الاستضافة (Option A) ⇒ لا تغيير (الأدلّة تحت).

**حالة:** IN PROGRESS.

**النتائج الكاملة + الإصلاحات (Phase B/C):**
1. **كشف ميتاداتا شات محذوف (MEDIUM → مُصلَح):** `delete_conversation` بتسيّب صفوف
   `notification_inbox` أثر تدقيق (بعنوان + نص)، وقبل الإصلاح `list_inbox`/`count_inbox`
   كانوا بيعرضوها في واجهة إشعارات الـ Mini App، و`list_watched` كان بيعرض عنوان شات
   خلال نافذة deleting/uncertain. الإصلاح: `_inbox_visibility_clause` (بقت `self` مش
   `@staticmethod`) بتضيف `NOT EXISTS (... deleted_conversations)` على النشط والأرشيف معًا،
   و`list_watched` بنفس الاستبعاد. الصفوف نفسها ما بتتحذفش (أثر تدقيق/استرجاع محفوظ).
   اختبارات: `tests/test_deleted_conversation_metadata_exposure.py` (9 اختبارات)؛ إثبات طفرة:
   4+2 تفشل بلا الإصلاح، والضوابط تعدّي.
2. **إشعارات outbox لشات محذوف (LOW → مُصلَح):** الإشعاران `_SANDBOX_NOT_READY_NOTICE`
   و`_OUTBOX_EXHAUSTED_NOTICE` (خاليان من المحتوى) كانا ممكن يتبعتوا لو الشات أخد شاهد حذف
   أثناء التحضير (بعد حرس المدخل). الإصلاح: `_tombstoned()` (fail-closed) قبل كل إرسال إشعار.
   اختبارات: `tests/test_outbox_notice_tombstone.py` (3)؛ إثبات طفرة: 2 تفشل بلا الحرس.
3. **`_API_CSP` كود ميت (LOW → مُصلَح):** كان معرّفًا وغير مستخدم (ضابط CSP ناقص لردود
   الـ API)، والتعليق فوقه كان بيوصف `_STATIC_CSP` خطأً. الإصلاح: ربطه بـ `_SECURITY_HEADERS`
   ⇒ كل ردود `_json`/`_attachment` بتاخد `default-src 'none'`، وتصحيح التعليق.
   اختبار: `test_api_responses_carry_restrictive_csp` في `tests/test_miniapp_api.py`.
4. **متجه توكن في الاختبارات (LOW → موثَّق):** `tests/test_miniapp_initdata.py` فيه توكن
   تيليجرام يشبه الحقيقي؛ لكنه **فيكتور توثيقي عام** من core.telegram.org (مش سر إنتاج).
   أُضيف تعليق صريح يوضّح ذلك (لا تغيير في القيمة لأن الفيكتور لازم يطابق التوثيق حرفيًا).
5. **SameSite/WebView (لا عيب):** `SameSite=Strict` متّسق مع same-origin (الواجهة والـ API
   على نفس الأصل)؛ الكوكي بيتولّد من داخل الصفحة المضمّنة ⇒ same-site. الوضع مقصود أمنيًا
   وما اتغيّرش. أُضيف قسم «نطاق دعم العميل» في MINI_APP.md يوضّح أن الفتح في متصفّح عادي
   خارج تيليجرام غير مدعوم عن قصد (مفيش initData).
6. **مستندات:** README (قسم الأمان: لا أسرار إنتاج + استبعاد الشات المتشاهد)، MINI_APP.md
   (كشف الشاتات المحذوفة + CSP ردود الـ API + نطاق العميل)، NOTIFICATIONS.md (§3.8) — كلها
   مطابقة للكود بلا مبالغة.

**البوابات (Phase C):** pytest **2034 passed** (exit 0؛ +13 اختبار جديد)؛ node **206/0**؛
pyflakes **exit 0** على bot/ automation/ main.py tests/؛ bandit **High=0** (5 Low/17 Medium
موثّقة)؛ pip-audit **No known vulnerabilities found**. ملفات F-1 الأربعة بايت-متطابقة (hash).

**حالة:** البوابات خضراء؛ في انتظار المراجعة المستقلة على الـ diff غير المُودَع.

## OHB2-TELEGRAM-EXISTING-CONVERSATION-REPOSITORY-CONTEXT-FIX — 2026-11-06

**الهدف:** التحقق من/إصلاح بلاغ: إرسال برومت جوه شات تيليجرام موجود (مربوط بمستودع) كان
بيعمل شات OpenHands جديد من غير مستودع بدل ما يبعت للشات الموجود.

**معايير القبول (12 بند في المهمة):** إعادة استخدام الشات الموجود، حفظ المستودع/الـ sandbox،
ممنوع الاستبدال الصامت بشات جديد، خطأ صريح لو التعيين مش قابل للحسم، استمرار الشاتات
المستقلة (إنشاء/موجود)، دعم ربط المستودع لاحقًا، حفظ التفويض/الملكية، منع التكرار عبر
إعادة المحاولة/التعافي، عدم إدخال مالك قاعدة/worker/معمارية بديلة.

**Phase 1 — تشخيص (قراءة فقط، بأدلّة):**
- تتبّع المسار كامل: `handle_text` → `take_awaiting` (kind=route/reply) → `_send_prompt` →
  `db.add_or_group_outbox` → `OutboxWorker` → `outbox._post_claimed` →
  `get_conversation(conversation_id)` ثم `client.send_message(conversation_id, text)`
  (POST `/app-conversations/{id}/send-message`). الإنشاء مسار منفصل تمامًا
  (`_start_new_chat`/`_create_chat` → `creation_jobs` → `client.start_conversation`
  = POST `/app-conversations`).
- **النتيجة: البلاغ غير قابل للتكرار على الكود الحالي.** مفيش أي fallback صامت بيعمل شات
  جديد لو الشات مش موجود: `get_conversation` بترجّع `{}` **من غير استثناء** (لما الـ API
  يرجّع 200 + قائمة فاضية) ⇒ المسار بيدخل فرع «sandbox غير جاهز» (`bump_outbox_attempt`)
  ويفضل `pending` (إعادة محاولة) بلا أي POST إرسال أو إنشاء. (تصحيح دقة من المراجعة المستقلة:
  المانع هو فرع sandbox، مش استثناء ApiError؛ النتيجة النهائية — مفيش إنشاء — صحيحة.)
- مفيش فقدان لمعرّف الشات: التوجيه (`awaiting_conversation_id`) هو المعرّف المستخدَم حرفيًا
  في `send_message`. المستودع بيتقرا من نفس الشات بعيدًا (`selected_repository`) ولا يحتاج
  تحميلًا محليًا ولا بيتغيّر أثناء الإرسال. الـ `sandbox_id` بيتاخد من نفس الشات.
- فحص كل الفروع (`origin/main`, `release/*`, `feature/*`, `agent/*`) ⇒ نفس المسار الصح.
- دليل تجريبي (عميل OpenHands حقيقي + `httpx.MockTransport` + SQLite معزولة): فتح شات مربوط
  بمستودع ثم إرسال برومتين ⇒ **صفر** نداء `POST /app-conversations`، ونداء واحد بالظبط
  `POST /app-conversations/{existing}/send-message`، والمستودع/الـ sandbox كما هما.

**Phase 2 — الإصلاح:** لا يوجد — لا عيب مؤكَّد في المسار الحالي ⇒ لا تغيير كود (AGENTS.md §6:
ممنوع تغييرات غير مطلوبة؛ §7: ممنوع ادّعاء إصلاح بلا دليل). لم تُلمس أي ملفات إنتاج.

**Phase 3 — اختبارات الانحدار:** أُضيف `tests/test_existing_conversation_repository_context.py`
(13 اختبارًا) يثبّت كل السيناريوهات الاثني عشر المطلوبة. إثبات الطفرة: بحقن fallback إنشاء
صامت مؤقتًا في `_post_claimed` يفشل الاختبار `test_missing_conversation_mapping_fails_safely_without_creation`
(ثم أُعيد `bot/outbox.py` بايت-متطابقًا: sha256 9b203e54…1024b).

**Phase 4 — البوابات:** pytest **2052 passed** (2039 أساس + 13)؛ node **206/0**؛ pyflakes
**exit 0**؛ bandit **High=0** (5 Low/17 Medium موثّقة)؛ pip-audit **No known vulnerabilities found**.

**الحالة:** DONE (لا عيب مؤكَّد؛ اختبارات انحدار مثبِّتة؛ كل البوابات خضراء). لا كتابة git،
لا نداءات إنتاج، Autopush غير مُفعَّل، ملفات F-1 غير المُودَعة لم تُلمس.

**المراجعة المستقلة (عدائية، Cloud API، محادثة `fbe4c0746a8449ce89be10367e2052cc`):**
- الحكم: **PASS-WITH-NOTES**. أكّدت: (أ) استنتاج Phase 1 صحيح (مفيش مسار إنشاء صامت عند
  إرسال برومت لشات موجود)؛ (ب) الاختبارات الـ13 سليمة وغير وهمية — أُعيد تشغيلها وأثبتت
  الطفرات: الباگ المُبلَّغ عنه حرفيًا (توجيه route/reply لـ `_start_new_chat(None, text)`)
  بيكسّر **9 اختبارات**؛ (ج) إضافة الاختبارات لوحدها بلا خطر HIGH/MEDIUM.
- ملاحظتان «HIGH» عند المراجع = **أثر استنساخ معروف**: المراجع بيشوف الـ commits المدفوعة بس،
  فحرّاس F-1 غير المُودَعة وملف الاختبار الجديد مش موجودين عنده (نفس ما هو موثَّق في ذاكرة
  المشروع عن المراجعات السحابية). لا يمثّلان عيبًا في تسليم المهمة.
- ملاحظة MEDIUM (دقة تقرير): اتصلّحت — المانع عند غياب الشات هو فرع «sandbox غير جاهز»، مش
  استثناء ApiError. النتيجة النهائية (مفيش إنشاء) صحيحة.
- ملاحظة خارج النطاق: المراجع رصد أن ثغرة outbox tombstone TOCTOU لسه **غير مطبَّقة في الشجرة
  المدفوعة** — لكنها **مطبَّقة محليًا** في `bot/outbox.py` غير المُودَع (69 سطرًا)؛ ده نطاق
  مهمة سابقة (OHB2-OUTBOX-TOMBSTONE-TOCTOU) ومسجَّل مغلقًا في الذاكرة، ومش نطاق مهمتنا دي.

**الحالة النهائية:** DONE.

---

# PROGRESS — OHB2-DUPLICATE-TELEGRAM-PROMPT-DISPATCH-ROOT-CAUSE-AND-FIX

## Goal
رسالة تيليجرام واحدة من المستخدم لازم تعمل **قرار معالجة واحد** بس: إرسال واحد لشات موجود،
أو إنشاء شات واحد — مش الاتنين. العَرَض المُبلَّغ عنه: برومت لشات موجود A (مربوط بمستودع S)
بيوصل لـ A **وكمان** بيعمل شات جديد B (بدون مستودع) ونفس البرومت بيتبعت له.

## Acceptance criteria
1. تحديث واحد ما يعملش إرسال لشات موجود **و** إنشاء شات جديد في نفس الوقت.
2. إعادة تسليم نفس التحديث (شبكة/إعادة تشغيل/تزامن) ما تعملش عملية OpenHands تانية.
3. المعالجة المتزامنة لنفس التحديث ⇒ قرار معالجة واحد بس.
4. توجيه الشات الموجود + سياق المستودع/الـ sandbox محفوظين.
5. أوامر «شات جديد» الصريحة + الشاتات المستقلة لسه شغالة.
6. رسائل متتالية شرعية (تحديثات مختلفة) ما تتشالْش غلط.
7. استرجاع الصندوق ما يعملش إنشاء شات مكرّر؛ النتائج الغامضة ما تعملش إنشاء بديل.
8. تفويض المستخدم/ملكية الشات لسه مفروضين.

## Root cause (confirmed)
- `Application.builder().concurrent_updates(True)`؛ وكل الـ handlers في مجموعة واحدة (0)،
  وPTB بينفّذ **handler واحد بس لكل مجموعة** (سليم). بس **مفيش ديدَب على مستوى التحديث**:
  `telegram.ext._updater` بيسجّل `_last_update_id` **بعد** ما يحط التحديث في الطابور
  (مش بعد تنفيذه)، ومفيش أي تتبّع لـ `update_id` في الكود.
- النتيجة: أي إعادة تسليم لنفس التحديث (انقطاع قبل تأكيد الـ offset ⇒ إعادة جلب بعد restart؛
  أو التحديث في الطابور مرتين) بتوصل لـ `handle_text` تاني. ولأن `take_awaiting` بتستهلك
  الحالة في المرة الأولى، فالمرة التانية بتشوف حالة مختلفة (مثلاً `newchat` بدل `route`)
  ⇒ **قرار معالجة تاني** مستقل (إرسال A + إنشاء B). ده يفسّر العَرَض حرفيًا.
- المساران نفسهما سليمان (مفيش fallback صامت)؛ المشكلة كانت في **غياب حاجز على مستوى
  التحديث**، مش في مسار الإرسال أو الإنشاء.

## Fix (smallest architecture-compatible)
- جدول **دائم** `processed_updates(update_id INTEGER PRIMARY KEY, processed_at TEXT)`
  (إضافي، `CREATE TABLE IF NOT EXISTS` ⇒ غير مدمّر للقواعد القديمة).
- `Database.mark_update_processed(update_id, now) -> bool` بـ `INSERT OR IGNORE` ذرّي
  (أول نداء يفوز؛ التزامن يعطي True واحد بس). + `prune_processed_updates(keep)` (تقليم
  عند الإقلاع، نافذة 50k) + `count_processed_updates()`.
- `handlers.dedupe_update` مسجّل في **group=-1** عبر `TypeHandler(Update, ...)` (أعلى
  أولوية، أول حاجة تتشغّل). أول مرة ⇒ نكمّل؛ مكرّر ⇒ `raise ApplicationHandlerStop`
  (يوقف كل المجموعات) **قبل أي عملية خارجية**.
- لا worker جديد، ولا مالك قاعدة تاني، ولا ادّعاء exactly-once خارجي (كشف تكرار فقط).

## Tests / mutation evidence
- جديد: `tests/test_duplicate_update_dispatch.py` — **18 اختبار** على **`Application.process_update`**
  (المدخل الكامل)، بقاعدة معزولة وعميل OpenHands وهمي (مفيش شبكة). يغطّي الـ12 سيناريو.
- اختبار العَرَض الحرفي `test_exact_reported_symptom_one_update_cannot_send_and_create`:
  تحديث واحد مرتين (route ثم newchat) ⇒ **إرسال واحد لـ A، صفر إنشاء**.
- **إثبات الطفرة**: حذف تسجيل الحاجز (`group=-1`) ⇒ 4 اختبارات تفشل، منها اختبار العَرَض
  الحرفي اللي بيرجّع `creates == [('برومت', None)]` (شات B بدون مستودع) + إرسال مكرّر
  لـ A — **نفس العَرَض المُبلَّغ عنه**. ثم أُعيد `bot/app.py` بايت-متطابق (sha256 063a85a4…).

## Verification (actual)
- `python -m pytest -q` ⇒ **2070 passed** (2052 أساس + 18)، 72 تحذير، ~79s.
- `node --test tests/frontend/*.test.js` ⇒ **206 pass / 0 fail**.
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ **exit 0**.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ **High 0** (Low 5، Medium 17).
- `python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.
- مجموعات مركّزة (handlers/app/outbox/grouping/u04/f02-f06/batch3r×2/batch-c/existing-context/
  miniapp_operations/resurrection/outbox_commands/db) ⇒ **399 passed**.

## Constraints honored
- لا commit/push/PR/merge/rebase/reset/clean/تبديل فرع. لا staging واسع. لا تعديل Mini App.
  Autopush غير مُفعَّل. لا نداءات إنتاج.
- ملفات F-1 (`bot/outbox.py`, `tests/test_outbox_tombstone_toctou.py`,
  `tests/test_existing_conversation_repository_context.py`, ومحتوى `.agent/PROGRESS.md`
  السابق) لم تُلمس (mtime قديم). التعديلات: `bot/app.py`, `bot/db.py`, `bot/handlers.py`,
  + ملف الاختبار الجديد + هذا القسم.

## Remaining risks / limitations
- الحاجز يمنع **إعادة تسليم نفس `update_id`**. لو تيليجرام (نظريًا) سلّم نفس الرسالة المنطقية
  بمعرّف تحديث **مختلف**، الحاجز مايمنعهاش (لكن إعادة التسليم الفعلية بتعيد نفس `update_id`).
- عقد at-most-once الخارجي زي ما هو: الـ CAS/`unknown` موجودين مسبقًا؛ الحاجز ما بيدّعيش
  exactly-once عبر APIs خارجية.
- سجل `processed_updates` بيكبر ببطء (تقليم 50k عند الإقلاع) — مقبول.

---

# PROGRESS — OHB2-DUPLICATE-DISPATCH-CRASH-CONSISTENCY-AND-FAILURE-REMEDIATION

## Goal
إغلاق مخاطر **فقد بيانات** و**معالجة مزدوجة** اتكشفت في تنفيذ حاجز منع تكرار التحديثات
اللي اتعمل قبل كده (OHB2-DUPLICATE-TELEGRAM-PROMPT-DISPATCH)، مع إصلاح سلوك الفشل.

## الخللان المؤكّدان في التصميم السابق (تسجيل عند الحاجز)
1. **نافذة فقد دائم (data loss):** الحاجز (`group=-1`) كان بيسجّل `update_id` «معالَج»
   **قبل** كتابة سجل العمل الدائم (outbox/creation). لو العملية ماتت/انقطعت في النافذة
   بين الحاجز والكتابة، إعادة تسليم نفس التحديث كانت **بتتخطّى** ⇒ البرومت يضيع للأبد
   (لا سجل، ولا إعادة محاولة).
2. **فشل مقفول ناقص:** لو فحص/تسجيل الحاجز رمى (قاعدة مقفولة)، PTB كان **بيكمّل** للمجموعة
   الجاية (اتأكّد تجريبيًا: PTB بيكمّل عند الاستثناء العادي، وبيبتلع `ApplicationHandlerStop`
   من غير ما يسجّله) ⇒ احتمال معالجة مزدوجة + ادّعاء صامت.

## الإصلاح (أصغر تغيير آمن)
- **الحاجز بقى فحص قراءة فقط** (`Database.update_is_processed`) — **ما بيكتبش** أي حاجة.
- **التسجيل «معالَج» بقى ذرّيًا مع كتابة السجل الدائم**: `_mark_processed_nocommit(update_id, now)`
  بيتنادى **جوه نفس معاملة** `add_or_group_outbox` / `add_creation_job` (INSERT OR IGNORE
  على مفتاح أساسي). النتيجة: إما الاتنين يتكتبوا معًا، أو ولا واحد ⇒ لا نافذة فقد، ولا ازدواج.
- **إغلاق سباق التزامن:** بما إن الحاجز قراءة، نداءين متزامنين لنفس `update_id` ممكن يوصلوا
  للكتابة. الفحص جوه `BEGIN IMMEDIATE` (قفل كتابة قبل القراءة) بيخلّي التاني يشوف «معالَج»
  ويرجع `0`. (`add_or_group_outbox` و `add_creation_job` الاتنين.)
- **عقد القيمة 0:** `_send_prompt`/`_start_new_chat` بيتعاملوا مع `0` (خسارة السباق) بـ
  `return` مبكر ⇒ **مفيش تأكيد كاذب** ولا عملية مكرّرة. مسارات Mini App بتستدعي بنفس العقد
  أصلًا (`if not outbox_id`).
- **فشل مقفول صريح:** `dedupe_update` عند فشل الفحص: `log.exception` (تتبّع كامل — لأن PTB
  بيبتلع الـ stop) + `raise ApplicationHandlerStop` ⇒ المجموعة 0 مابتشتغلش (مفيش تنفيذ مزدوج)،
  والخطأ بيتسجّل (مفيش توه صامت).

## النطاق والمقايضة (مقصودة، موثّقة في docstring)
- العمليات اللي **مابتعملش** سجل دائم (رد/توجيه/أوامر/أزرار) مش مسجّلة «معالَج» ⇒ إعادة
  تسليمها بتعيد الرد. أغلبها قراءة/idempotent، وقليل بيغيّر حالة صغيرة (مثل `notif:toggle`).
- **المقايضة مقصودة:** إغلاق نافذة **فقد البرومت** (الأثر الأعلى) اتقدّم على منع تكرار تبديل
  الإشعارات (إعادة تسليم كولباك نادرة + أثر بسيط قابل للرجوع). **الالتزام القائم** «تحديث
  واحد ⇒ قرار إرسال/إنشاء واحد» محفوظ بالكامل (وهو موضوع التقرير الأصلي).
- السبب: البديل (تسجيل عند الحاجز + تعافي عند الإقلاع) بيحوّل المقايضة من «فقد البرومت»
  لـ «منع تنفيذ تاني لتحديث لسه ما اتنفّذش» — نفس عدم الحتمية، مش حلها. الفحص-القراءة
  يحسم الحالة الصحيحة بلا تخمين.

## الاختبارات (جديد: 5 اختبارات في `tests/test_duplicate_update_dispatch.py` ⇒ الإجمالي 23)
1. `test_guard_is_read_only_marker_written_with_durable_record` — الحاجز مش بيسجّل؛ الكتابة
   الدائمة هي اللي بتسجّل.
2. `test_guard_db_error_fails_closed_stops_handlers_and_logs` — فشل القاعدة ⇒ مفيش صندوق،
   مفيش إرسال، وخطأ مسجّل (caplog).
3. `test_same_update_second_write_in_transaction_rejected` — كتابة تانية بنفس `update_id`
   ⇒ `0` (سجل واحد بس).
4. `test_two_distinct_updates_both_written` — تحديثين مختلفين ⇒ سجلين (مفيش رفض كاذب).
5. `test_crash_between_guard_and_durable_write_does_not_lose_prompt` — عطل بعد الحاجز وقبل
   الكتابة ⇒ إعادة التسليم **تنفّذ** (مفيش فقد).

## إثبات الطفرة (mutation)
- حذف الفحص الذرّي جوه المعاملة (الموضعين) ⇒ `test_same_update_second_write_in_transaction_rejected`
  يفشل (`assert 1 == 0`). ثم أُعيد `bot/db.py` بايت-متطابق.
- إرجاع الحاجز للتصميم القديم (`mark_update_processed` عند الحاجز) ⇒
  `test_crash_between_guard_and_durable_write_does_not_lose_prompt` يفشل (البرومت بيضيع).
  ثم أُعيد `bot/handlers.py` بايت-متطابق.
- تحقّق تجريبي مباشر لـ PTB 22.8: استثناء عادي في handler ⇒ بيتسجّل (بيكمّل للمجموعة الجاية)؛
  `ApplicationHandlerStop` ⇒ بيتلغطّى وبيمنع المجموعة الجاية، **بدون** أي لوج ⇒ لذا بنسجّل بنفسنا.

## Verification (actual)
- `python -m pytest -q` ⇒ **2075 passed** (2070 أساس + 5)، 72 تحذير، ~78s.
- `python -m pyflakes bot/ tests/` ⇒ **exit 0**.
- الملفات المعدّلة: `bot/db.py`, `bot/handlers.py`, `bot/app.py`, `README.md`,
  `tests/test_duplicate_update_dispatch.py`, وهذا القسم. مسارات F-1 لم تُلمس.

## Remaining risks / limitations
- إعادة تسليم **كولباك يغيّر حالة صغيرة** (مثل تبديل الإشعارات) ممكن تتكرّر (موثّق أعلاه).
- الحاجز يمنع إعادة تسليم **نفس `update_id`**؛ معرّف تحديث مختلف لنفس الرسالة المنطقية لا
  يُمنع (نفس القيد السابق).
- عقد at-most-once الخارجي زي ما هو (CAS/`unknown` مسبقًا) — الحاجز ما بيدّعيش exactly-once.

---

# PROGRESS — OHB2-ONE-SHOT-ROUTING-CRASH-CONSISTENCY

## Goal
إغلاق نافذة الفقد المؤكّدة للحالات لمرة واحدة (reply/newchat/reposearch) + معالجة
P2 (فشل القاعدة) و P3 (تبديل الإشعارات المكرّر) — بدون أي مخزن/worker جديد.

## Acceptance criteria
1. استهلاك الحالة لمرة واحدة + كتابة العمل الدائم = معاملة SQLite واحدة (أو تعافٍ مكافئ).
2. اختبار انحدار بيفشل لو فصلنا الاستهلاك عن الكتابة (mutation-verified).
3. حمايات منع التكرار الحالية سليمة. 4. لا ارتداد F-1/تفويض. 5. pytest + pyflakes يعدّوا.
6. الـ diff بيحفظ شغل المستخدم. 7. مفيش نشر/commit/push.

## Root cause (مؤكّد مستقلًا)
`handle_text` كان بينادي `take_awaiting` اللي **بيـcommit استهلاك** الحالة لمرة واحدة،
وبعدين معاملة **تانية** بتكتب السجل الدائم. عطل بينهم = فقد دائم (الحالة اتمسحت، مفيش سجل،
وإعادة التسليم بتلاقي مفيش حالة).

## الإصلاح (أصغر تغيير آمن، بدون تغيير المعمارية)
- `handle_text` بقى **يقرأ بدون استهلاك** (`Database.awaiting_state`)، و`route` بيتجدّد
  (`renew_awaiting`)، والحالة المنتهية بتتمسح وتتبلّغ (زي الأصل).
- `add_or_group_outbox`/`add_creation_job` بياخدوا `consume_awaiting=(telegram_id, kind)`:
  الفحص + مسح الحالة + كتابة السجل الدائم + علامة «معالَج» **جوه نفس `BEGIN IMMEDIATE`**.
  حالة متغيّرة/منتهية ⇒ رجوع 0 بدون كتابة. استثناء ⇒ rollback للكل.
- `consume_one_shot_awaiting` لبحث المستودعات (مساره مافيهوش سجل دائم): بيعمل الحالة +
  علامة «معالَج» ذرّيًا **بعد** إرسال القايمة (عطل قبل كده ⇒ إعادة تنفيذ، قايمة مكرّرة غير ضارة).
- P3: `Database.toggle_notifications_once(update_id, now)` — التبديل + العلامة في معاملة
  واحدة؛ نفس `update_id` ⇒ مفيش تبديل تاني؛ `update_id` مختلف ⇒ تبديل عادي.
- P2 (موثّق غير مُصلَح): fail-closed زي ما هو + توضيح الحدود في docstring `dedupe_update`
  (مفيش requeue؛ `drop_pending_updates=True` ⇒ إسقاط نادر محتمل وقت عطل قاعدة عابر).

## Verification (actual)
- `python -m pytest -q` ⇒ **2094 passed** (2075 + 19 جديد)، 72 تحذير.
- `python -m pyflakes bot/ tests/` ⇒ **exit 0**. `bandit -lll -s B613` ⇒ **exit 0**.
- mutation 1 (فصل الاستهلاك في handlers) ⇒ 7 اختبارات تفشل. mutation 2 (شيل حاجز P3) ⇒ 1 يفشل.
- ملفات المهمة: `bot/db.py`, `bot/handlers.py`, `README.md`, `tests/test_one_shot_awaiting_atomicity.py`, هذا القسم.

---

# PROGRESS — OHB2-SW04 + OHB2-SW05 (تفويض upstream + فشل التسليم)

## Goal
إصلاحان ضيّقان: (SW-04) الحفاظ على تمييز `UPSTREAM_ERROR` من `_authorized_conversation`،
و(SW-05) إيقاف تجاهل فشل `_edit_or_send()` الصامت. بدون لمس SW-02، ولا F-1، ولا الاستطلاع/
الإقرار/إدارة offset، وبدون أي مكوّن معماري جديد.

## Acceptance criteria
1. فشل `/users/me` (upstream) يفضل `UPSTREAM_ERROR` (502) ولا يتحوّل لـ `UNAUTHORIZED` (403).
2. غياب الهوية (`{}`/بلا id) لسه `UNAUTHORIZED` (فشل مغلق محفوظ). 3. كل مستدعي التفويض
   مايحوّلش عطل الخدمة لرفض تفويض، وماينفّذش عملية من غير تفويض مؤكّد. 4. كل مستدعي
   `_edit_or_send` المتأثّر يتعامل مع `False`؛ مفيش نجاح كاذب؛ مفيش استثناء بيطلع من فرع فشل.
5. pytest + pyflakes + bandit يعدّوا. 6. مفيش commit/push/نشر. 7. شغل المستخدم محفوظ.

## Root causes (مؤكّدة تجريبيًا)
- SW-04: `IdentityCache.owner_id()` كان بيحوّل أي `ApiError` من `/users/me` لـ None، فـ
  `authorize_conversation_detailed` بتحوّله `UNAUTHORIZED` ⇒ عطل 429/503/مهلة يبان رفض
  تفويض عادي (403) بدل upstream (502) — على البوت والـ Mini App.
- SW-05: `show_status`/`show_cost` كانوا بيتجاهلوا القيمة الراجعة؛ وفرع «too long» في
  `_edit_or_send` كان بيرمي استثناء الإرسال البديل للخارج بدل ما يرجّع False.

## الإصلاح (أصغر تغيير آمن)
- `bot/files.py`: `IdentityCache.owner_id_detailed()` جديدة تفرّق (`UPSTREAM_ERROR` مقابل
  `UNAUTHORIZED`)؛ `owner_id()` بقت غلاف متوافق يرجّع الهوية فقط (بلا تغيير سلوك).
  `authorize_conversation_detailed` بتستخدم التفصيل. الاتنين لسه رفض مغلق (مفيش نجاح).
- `bot/handlers.py`: `_edit_or_send` بترجّع False عند فشل الإرسال البديل (بلا استثناء)؛
  `show_status`/`show_cost`/`open_conversation` (فرعا الرفض وخطأ التبادل) بيفحصوا النتيجة
  ويسجّلوا تحذير صريح. توثيق docstring محدّث.
- تحديث اختبارين قديمين كانوا بيثبّتوا التلبيس القديم (`test_a2_owner_cache.py`,
  `test_files_service.py`) + ملف انحدار جديد `tests/test_sw04_sw05_authz_upstream_and_delivery.py`.

## Verification (actual)
- `python -m pytest -q` ⇒ **2231 passed** (الأساس 2183 + 48 صافي جديد)، 72 تحذير.
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ **exit 0**.
- `bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High: 0. `node --test tests/frontend/*.test.js` ⇒ 206 pass.
- `pip-audit -r requirements-dev.txt` ⇒ No known vulnerabilities found.
- mutation: إرجاع تلبيس SW-04 ⇒ 3 اختبارات تفشل؛ إرجاع رمي SW-05 ⇒ 1 يفشل؛ تجاهل النتيجة ⇒
  1 يفشل؛ تجاهل فرعي open ⇒ 2 يفشلون. كل الملفات أُعيدت بايت-متطابق بعد كل طفرة.

## Remaining risks / limitations
- `show_status`/`show_cost` ما زالا بيسجّلوا فشل التسليم بدل ما يعيدوا المحاولة (مفيش retry
  أعمى — ممنوع منعًا لتكرار الرسايل). المستخدم ممكن ما يشوفش الرد، لكن مفيش ادعاء نجاح كاذب.
- SW-02 (لَوْ LOW): مؤجّل — ما اتلمسش.

## Assumptions / decisions
- التمييز SW-04: «فشل upstream في `/users/me`» ⇒ `UPSTREAM_ERROR`؛ «الهوية غائبة/ناقصة» ⇒
  `UNAUTHORIZED`. الاتنين رفض مغلق، فالقرار الأمني (ممنوع) ما اتغيّرش.
- اخترت تحديث اختبارين قديمين بدل تركهما يفشلان (تثبيت السلوك القديم الخاطئ كان هيكسر البوابة).

---

# PROGRESS — OHB2-MANUAL-POLLING-OUTCOME-AND-ACK-BOUNDARY-CORRECTION

## Goal
إغلاق المشاكل الخمس غير المحلولة في تصميم الـ Manual Polling (من مراجعة التصميم السابقة):
(1) نتيجة معالجة **دائمة** تُكتب ذرّيًا مع عملية القاعدة اللي بتنفّذ نية التحديث،
(2) فشل الـ handlers المُبتلَع ما يتحوّلش لنجاح، (3) حدّ الإقرار = أطول بادئة مؤهّلة
بترتيب الاستقبال (مش max+1)، (4) معاملة ذرّية للنتائج + حدّ الإقرار (restart-safe)،
(5) تحليل آثار جانبية خارجية قبل الـ commit. **بدون** تنفيذ ترحيل الـ Manual Polling.

## Acceptance criteria
1. النجاح الدائم مُثبَت من معاملة قاعدة مُـcommitted (عمود outcome) — مش من رجوع الـ handler.
2. الاستثناءات المُبتلَعة/النتائج الغامضة ما تتقبلش كنجاح (fail-closed: مفيش سجل مؤهّل ⇒ غير مؤهّل).
3. حدّ الإقرار = أطول بادئة مؤهّلة بترتيب الاستقبال، وبيتعامل مع فجوات المعرّفات.
4. كتابة النتائج + الحدّ المحلي ذرّية (معاملة واحدة) وrestart-safe.
5. سلوك crash/retry للآثار الجانبية الخارجية محلَّل ومغطّى باختبارات أو معلَّم UNRESOLVED.

## Plan
1. `bot/update_outcomes.py`: ثوابت النتائج + تصنيف الفشل + `acknowledgment_boundary()` (نقي).
2. `bot/db.py`: عمود `outcome` + جدول `update_failures` + APIs + `commit_batch_outcomes` + حدّ الإقرار.
3. `bot/handlers.py`: error handler + تسجيل الفشل في مسارات الابتلاع.
4. `bot/app.py`: تسجيل error handler.
5. `tests/test_manual_polling_outcome_and_ack.py`: اختبارات مركّزة.
6. التحقق الكامل: pytest + pyflakes.

## Assumptions / decisions
- **بدون** تبديل فرع (المهمة منعت `switch branches` صراحةً) ⇒ العمل على `main` بدون commit/push.
- **بدون** ربط بحلقة الاستطلاع الحيّة (تغيير دلالات الإقرار/الـ offset = ممنوع) ⇒ المكوّنات مكتبة + اختبارات.
- `update_is_processed` (ديدَب) ما اتغيّرش؛ الأهلية للإقرار بقت على `outcome` (fail-closed).
- `update_failures` جدول منفصل ⇒ ما يلمسش دلالات الديدَب.

## Results (verified)
- `pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `python -m pytest -q` ⇒ **2348 passed** (baseline 2315 + 33 جديد)، 72 warnings.
- الجديد: `tests/test_manual_polling_outcome_and_ack.py` (33 اختبار) — كلها بتنجح.
- ملفات معدّلة في المهمة دي: `bot/update_outcomes.py` (جديد), `bot/db.py`,
  `bot/handlers.py`, `bot/app.py`, `tests/test_manual_polling_outcome_and_ack.py` (جديد),
  `.agent/PROGRESS.md`.
- محفوظات محميّة (لم تُلمس): `bot_state.sqlite3` sha256 = 72453e96…09463318،
  `AGENTS.md` sha256 = d6ceda4e…f6565bc4، WAL فاضي، SHM زي ما هو.
- Branch `main`، HEAD `1b201ba0…` — **مفيش** commit/push/PR.

## الحدود المعمارية اللي **ما اتعبرتش** (تحتاج موافقة منفصلة)
- الحدّ المحلي (`commit_batch_outcomes`/`get_acknowledgment_boundary`) **مش** موصول
  بحلقة استطلاع حيّة، ولا اتغيّر `getUpdates`/offset/`drop_pending_updates`/دلالات الإقرار.
  ربط الحدّ بـ `getUpdates(offset=boundary+1)` = **تغيير معماري** ممنوع في المهمة دي.
- `delete_conversation_confirm`: حذف الشات البعيد **مش** idempotent بالكامل (الـ CAS
  بيمنع الطمس، بس إعادة المحاولة ممكن تعمل DELETE تاني ⇒ 404 مبهم ⇒ تسوية تحقق).
  المسار ده لسه زي ما هو (مفيش تغيير دلالات) ومعلَّم UNRESOLVED.

---

# PROGRESS — OHB2-MANUAL-POLLING-HANDLER-OUTCOME-COVERAGE

## Goal
إغلاق فجوات تسجيل نتائج المعالجات اللي حدّدها OHB2-MANUAL-POLLING-ACK-INTEGRATION-DESIGN:
كل تنفيذ ذي صلة لأي معالج تيليجرام لازم يسجّل **نتيجة صريحة مصنّفة صح** قبل ما يرجع،
والفشل الغامض/غير المحسوم يفضل **غير مؤهّل** (fail-closed).

## Acceptance criteria
1. كل مسار رجوع ذي صلة في المعالجات المسجّلة (26) عنده نتيجة مصنّفة (durable/ignored/
   ambiguous/transient/permanent) — مش رجوع بلا نتيجة.
2. `durable_completed` بس عند عملية قاعدة **مُـcommitted** فعلًا (مفيش نجاح كاذب).
3. النتائج الغامضة/الفشل المُبتلَع ⇒ `partial_or_unknown`/`failed_*` (غير مؤهّل).
4. مسار الديدَب الفاشل ما يتحوّلش لتجاهل/نجاح صامت.
5. pytest + pyflakes + bandit يعدّوا. 6. مفيش commit/push. 7. شغل المستخدم محفوظ.

## Plan (done)
1. helpers جديدة في `bot/handlers.py`: `mark_ambiguous_external`, `mark_display_failed`,
   `mark_failed_permanent` + إعادة استخدام الموجودة.
2. ربط العلامات بكل نقاط رجوع المعالجات المسجّلة (تفويض/قراءة/عمليات دائمة/فشل عرض).
3. إصلاح أخطاء الإدراج (indent)، وإزالة علامات غير قابلة للوصول/خاطئة.
4. `tests/test_manual_polling_handler_outcome_coverage.py` — اختبارات انحدار مركّزة.
5. تعديلات دقّة: مسار الرفض 4xx في `list_conversations` بقى `explicitly_ignored`
   (المسار التشغيلي اترفع فوقه)؛ حالة الانتظار **المنتهية** في `handle_text` بقت
   `explicitly_ignored` (البرومت ما اتنفّذش عمدًا) بدل `durable_completed`؛ `_send_prompt`
   للنص الفاضي بقى `explicitly_ignored`.

## Results (verified)
- `python -m pytest -q` ⇒ **2375 passed**، 72 warnings، ~97s (baseline الجلسة 2348 + 27 جديد).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ exit 0 (High 0).
- `node --test tests/frontend/*.test.js` ⇒ 219 pass / 0 fail.
- `python -m pip_audit -r requirements-dev.txt` ⇒ No known vulnerabilities found.
- إثبات الطفرة: حذف تسجيل فشل الديدَب ⇒ `test_dedupe_db_failure_records_failure_and_stops` يفشل.
- الملفات المعدّلة في المهمة: `bot/handlers.py`،
  `tests/test_manual_polling_handler_outcome_coverage.py` (جديد)، `.agent/PROGRESS.md`.
- Branch `main`، HEAD `1b201ba0…` — **مفيش** commit/push/PR.

## Assumptions / decisions
- «حالة انتظار منتهية» = تجاهل صريح (مفيش نية دائمة معلّقة)، مش إتمام دائم.
- مسار `_show_repos` بلا `update` ⇒ ما بيتسجّلش جواه (المستدعي بيسجّل) — مقصود.

---

## OHB2-STAGE2-CUSTOM-POLLING-DURABLE-ACK-IMPLEMENTATION (منفّذ)

### Goal
تنفيذ Stage 2 (القرارات المعتمدة D0–D5): حلقة استطلاع مخصّصة (Option A: `updater(None)` +
`getUpdates` مخصّص) + حدّ إقرار دائم، مع حلّ فجوة ADR §22.2 (Option 2: تسجيل «مفيش handler»).

### Acceptance criteria (مُتحقّقة)
1. التطبيق مبني بـ `updater(None)` ⇒ مفيش Updater/`run_polling` ⇒ **مفيش poller تاني**.
2. الإقلاع: `deleteWebhook(drop_pending_updates=False)` ثم `offset = B+1` أو `None` (**حفظ المعلّق**).
3. `allowed_updates=["message","callback_query"]` + fallback `handle_unmatched_update` يسجّل
   `explicitly_ignored` (بدون كتابة فوق نتيجة محفوظة، بدون تحويل استثناء لتجاهل).
4. الحكم من **نتيجة دائمة** (`db.update_outcome`)، الافتراضي `partial_or_unknown` (fail-closed).
5. `commit_batch_outcomes`: نتائج + حدّ **ذرّية** + **مونوتونية** (مايتراجعش).
6. الرفض الآمن للمرفقات سليم؛ حالة P0 لسه `BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION`.

### Changes
- `bot/polling.py` (**جديد**): `TelegramPoller` (bootstrap/fetch/dispatch_and_wait/collect_outcomes/
  commit/advance_offset/backoff/stop) + `run_bot` (تنظيم دورة الحياة).
- `bot/app.py`: `.updater(None)` + تسجيل `handle_unmatched_update` كآخر handler في group 0.
- `bot/handlers.py`: `handle_unmatched_update` (fallback آمن).
- `bot/db.py`: حارس مونوتونية الحدّ جوه `commit_batch_outcomes`.
- `main.py`: `asyncio.run(run_bot(app))` بدل `run_polling(drop_pending_updates=True)`.
- `tests/test_startup_policy.py`: تحديث العقد (مفيش `run_polling`).
- `tests/test_stage2_custom_polling.py` (**جديد**): 32 اختبار انحدار.

### Results (verified)
- `python -m pytest -q` ⇒ **2507 passed**، 72 warnings (baseline 2478 + 29 صافي جديد).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `node --test tests/frontend/*.test.js` ⇒ 219 pass / 0 fail.

### Known limits / NOT implemented
- §28.4 (مخطط `ack_offset_submitted/confirmed` + علم poison) ⇒ **لم يُنفَّذ** (خارج النطاق).
- **مفيش ادّعاء exactly-once خارجي** (at-most-once + إعادة تسليم idempotent).
- فجوة §18.2 (تأكيد نداء `getUpdates` بعد انهيار) غير قابلة للتجنّب — محفوظة.
- الحجب head-of-line لتحديث فاشل مقصود (fail-closed) ويُعاد تسليمه لاحقًا.

### Assumptions / decisions
- الـ fallback بيكتب النتيجة بنفسه (مصدر حقيقة واحد) بدل تتبّع «لمسه handler».
- «مفيش handler» ⇒ `explicitly_ignored` (مؤهّل)؛ «handler لكن مفيش نتيجة» ⇒ `partial_or_unknown`.

---

## OHB2-PLAN-01-STAGE3-SAFE-RETENTION (منفّذ)

### Goal
تقليم آمن لسجل `processed_updates` بعد ما الحدّ الدائم (Stage 2) بقى مؤثّرًا.

### Acceptance criteria (مُتحقّقة)
1. التقليم يشيل بس الصفوف `update_id <= الحدّ` (الذيل غير المؤكَّد يفضل دايمًا).
2. مفيش حدّ ⇒ **no-op** (مفيش تقليم بلا watermark).
3. `keep` بيسيب أحدث `keep` صف من اللي `<= الحدّ` بس.
4. النداء في `_post_init` بيقرا `get_acknowledgment_boundary()` ويمرّره.

### Changes
- `bot/db.py`: `prune_processed_updates(keep=None, boundary=None)` واعيًا بالحدّ.
- `bot/app.py`: الـ `_post_init` بيمرّر الحدّ الدائم للتقليم.
- `tests/test_duplicate_update_dispatch.py`: 4 اختبارات (no-op / `keep=None` / الذيل محفوظ / نافذة keep).
- `tests/test_app.py`: 2 اختبارات (ربط الـ post_init بالحدّ + no-op بلا حدّ).

### Results (verified)
- `python -m pytest -q` ⇒ **2516 passed**، 72 warnings.
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ exit 0.
- **إثبات طفرة:** شيل فلتر الحدّ ⇒ اختبار يفشل؛ فرّغ فرع `keep=None` من الحدّ ⇒ اختباران يفشلان.

### Known limits
- التقليم لسه **عند الإقلاع بس** (زي قبل) — مقصود (أصغر تغيير). لو الحدّ مونوتوني دايمًا فالتقليم
  المتكرّر أثناء التشغيل ممكن مستقبلًا، لكنه خارج نطاق Stage 3.

---

## OHB2-STAGE2-HIGH-ACK-BLOCKING-FIX (منفّذ — بلا commit بعد)

### Goal
إصلاح عيب حجب الإقرار (HIGH) اللي أثبتته المراجعة العدائية المستقلة على `907b20d`:
`open_conversation`/`copy_reply`/`full_reply` يرجعوا على مسارات الرفض النهائي/فشل العرض
بلا **نتيجة دائمة** ⇒ `partial_or_unknown` (غير مؤهّل) ⇒ الحدّ/الـ offset يفضلوا ثابتين ⇒
إعادة تسليم لا نهائية تحجب كل التحديثات اللي بعدها.

### Acceptance criteria (مُتحقّقة)
1. كل مسار رفض نهائي مؤكّد يسجّل نتيجة دائمة مؤهّلة (`explicitly_ignored`).
2. فشل عرض تيليجرام **مايتحوّلش** لنجاح/تجاهل (`failed_transient`، غير مؤهّل).
3. الفشل التشغيلي upstream (5xx/429/بلا كود) لسه **ينتشر** (SW-07) — مايتحوّلش لتجاهل.
4. الحدّ والـ offset يتقدّموا بعد التحديث الحاجب، والتحديث اللي بعده يتعالج.
5. تحديث غير مؤهّل سابق لسه يحجز الحدّ (مفيش تجاوز).

### Changes
- `bot/handlers.py`: `mark_explicitly_ignored` بره شرط `UPSTREAM_ERROR` في فرعي
  `_conv is None` لـ `copy_reply`/`full_reply` + فرع `conv is None` لـ `open_conversation`؛
  و`mark_display_failed` لفرع فشل عرض فتح الشات.
- `tests/test_stage2_high_ack_blocking_fix.py`: 25 اختبار انحدار (نتيجة/أهلية فعلية +
  end-to-end عبر `TelegramPoller`).

### Results (verified)
- `python -m pytest -q` ⇒ **2541 passed** (2516 + 25 جديد)، 72 warnings.
- `node --test tests/frontend/*.test.js` ⇒ **219 pass / 0 fail**.
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0**.
- `python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.
- **إثبات طفرة:** إرجاع `bot/handlers.py` لأصل `907b20d` ⇒ **16 اختبار يفشل**؛ الإصلاح ⇒ 25 pass.

### Known limits / decisions
- سياسة فشل العرض: **عابر** (`failed_transient`) — نفس سياسة `show_status/show_cost`؛
  مفيش `mark_permanent` لأن العبور التالي بيحاول تاني (سلوك مقصود).
- Stage 3 لم يُلمس. P0 لسه مؤجّل. Stage 5/SW-02 لم يُلمس. مفيش commit/push/PR/نشر.

---

# PROGRESS — OHB2-STAGE4-F1-FAIL-CLOSED-OPERATIONAL-ACK-FIX (منفّذ)

## Task ID
`OHB2-STAGE4-F1-FAIL-CLOSED-OPERATIONAL-ACK-FIX`

## الحالة
`DONE` — إصلاح F1 مطبَّق ومُتحقَّق منه (بلا commit/push/PR/نشر).

## Goal
حلّ عيب Stage 4 F1 المؤكَّد: `show_status`/`show_cost` كانوا بيسجّلوا `explicitly_ignored`
(نتيجة **مؤهّلة** للإقرار) لأي `conv is None`، بما فيه **الفشل التشغيلي** upstream
(5xx/429/مهلة/انقطاع) ⇒ تحديث عرض فاشل تشغيليًّا كان بيتقبل كأنه اتعالج (الحدّ/الـ offset
يتقدّموا فوقه، ومفيش إعادة محاولة بعد التعافي). مطلوب: الفشل التشغيلي ⇒ `failed_transient`
(غير مؤهّل، fail-closed)، مع الحفاظ على الرفض النهائي المؤكّد `explicitly_ignored`.

## Baseline (مُتحقَّق منه قبل التغيير)
- Branch: `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD: `907b20d`؛ parent/origin-main: `a29164f`.
- `git status --short`: ` M .agent/PROGRESS.md`، ` M bot/handlers.py`، `?? tests/test_stage2_high_ack_blocking_fix.py`.
- إصلاح Stage 2 HIGH لسه **غير مُودَع** (محفوظ كما هو). عيب F1 **اتأكّد** على الشجرة الحالية (500/429 ⇒
  `explicitly_ignored`, eligible=True) قبل التعديل.

## Root cause
`show_status`/`show_cost` كانوا بيستخدموا الغلاف `_authorized_conversation` اللي **بيسقّط**
`status`/`exc`، فمسار `conv is None` ماكانش بيفرّق بين فشل تشغيلي (5xx/429/بلا كود) ورفض
نهائي مؤكّد (404/403/NOT_FOUND/DELETED/UNAUTHORIZED) ⇒ الاتنين `mark_explicitly_ignored`.

## Changes (ملفات + سبب)
- `bot/handlers.py`:
  - دالة جديدة `mark_operational_failure(update, context, reason)` — تسجيل **صارم** `FAILED_TRANSIENT`
    (لو تعذّر التسجيل ⇒ **يرفع**، ممنوع نجاح صامت).
  - `show_status`/`show_cost`: استخدام المسار المفصّل `_authorized_conversation_status`؛ عند `conv is None`:
    فشل تشغيلي (`UPSTREAM_ERROR` وبلا رفض متوقّع) ⇒ `mark_operational_failure` (غير مؤهّل)؛ غير كده
    (رفض نهائي مؤكّد) ⇒ `mark_explicitly_ignored` (مؤهّل). نجاح العرض/فشل التسليم زي ما كانوا.
- `tests/test_stage4_f1_status_cost_operational_ack.py` (**جديد**): 28 اختبار (status/cost ×
  500/502/503/429/مهلة/انقطاع/404/403/NOT_FOUND/نجاح/فشل تسليم/فشل تسجيل + E2E عبر `TelegramPoller`
  للحدّ والـ offset + التعافي بإعادة التسليم).
- `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md`: صف في §30.2 + قسم **§37** (سياسة F1 الكاملة).
- `.agent/PROGRESS.md`: القسم ده.

**لم يُلمس:** `bot/db.py`، `bot/polling.py`، `bot/update_outcomes.py`، `bot/app.py` (البنية fail-closed
القائمة أُعيد استخدامها كما هي). إصلاح Stage 2 HIGH محفوظ بايت-متطابق. Stage 3 سليم.

## Tests / Results (فعلية)
- `tests/test_stage4_f1_status_cost_operational_ack.py` ⇒ **28 passed**.
- **إثبات طفرة (F1):** إرجاع فرعي F1 لأصل السلوك القديم ⇒ **17 failed / 11 passed** (الاختبارات بتكشف
  العيب)؛ بعد الاسترجاع ⇒ 28 pass. الملف اتأكّد بايت-متطابق (sha256 `da589518…b748`).
- الحزم المركّزة (sw07/sw04-sw05/manual-polling-outcome/stage2-high/b06/stage2-custom/dup-dispatch) ⇒ **230 passed**.
- Full suite: **2569 passed** (2541 + 28 F1)؛ node **219 pass**؛ pyflakes exit 0؛ bandit High 0؛ pip_audit clean.

## Acknowledgement boundary / offset
- E2E: فشل تشغيلي ⇒ `failed_transient` مُثبَّت ⇒ الحدّ `None` والـ `_next_offset` `None` (مااتقدّمش)؛
  التحديث اللي بعده **مؤهّل** بس الحدّ واقف عند الأول (مفيش تجاوز). الرفض النهائي (404) ⇒ الحدّ يتقدّم.
- التعافي: تحديث الفشل **مايسجّلش** «معالَج» ⇒ إعادة التسليم تنفّذ تاني ⇒ لو نجح ⇒ `explicitly_ignored` ⇒ الحدّ يتقدّم.

## Remaining limitations
- لو فشل OpenHands التشغيلي **دائم**، الحدّ/الـ offset يتوقّفوا عند أول تحديث عالق (حجب head-of-line)
  لحد التعافي. سلوك fail-closed **مقصود**. **مفيش** مسار تجاوز تلقائي ولا آلية poison bypass.
  التعافي: إعادة تسليم ناجحة بعد زوال الفشل، أو قرار منفصل لتجاوز poison (§28.4، مؤجّل).
- المسارات التانية (`open`/`copy`/`full`) بتستخدم **الانتشار** (raise) للفشل التشغيلي (سلوك قائم، مش
  جزء من F1). توحيد الأسلوبين قرار منفصل — **لم يُنفَّذ**.

## Current Stage 4 status
`DONE` — F1 مُصلَح ومُتحقَّق منه. Stage 4 اكتمل (كان موقوفًا على قرار F1).

## Safety
مفيش commit/push/PR/merge/deploy/نداء إنتاجي/وصول أسرار. Stage 2 HIGH محفوظ. Stage 3 سليم.
§28.4 وStage 5/SW-02 لم يُلمسا. P0 لسه مؤجّل بقرار منتج.

## إغلاق تغطية LOW — OHB2-STAGE4-F1-LOW-COVERAGE-CLOSURE (2026-11-11)
المهمة: إغلاق ملاحظتي LOW من المراجعة العدائية المستقلة (`OHB2-STAGE4-F1-INDEPENDENT-ADVERSARIAL-REVIEW`).
**اختبارات فقط** — مفيش تعديل تنفيذ. النطاق: ملف Stage 4 F1 + هذا السجل.

- **Test A — فشل تسليم رسالة الخطأ:** فشل OpenHands تشغيلي + فشل تسليم رسالة الخطأ (`BadRequest`).
  `_safe_edit` بيعيد رفع الاستثناء (مش "not modified") ⇒ التنفيذ يتوقف **قبل** أي تسجيل.
  الثابت: التحديث **مستحيل يبقى مؤهّل** ومفيش `explicitly_ignored`. ملاحظة دقيقة: في نداء الـ handler
  مباشرة النتيجة `None`؛ عبر حلقة الاستطلاع الحقيقية معالج الأخطاء بيسجّل `failed_permanent` —
  الاتنين **غير مؤهّلين**، فالاختبار بيؤكّد على عدم الأهلية (مش على قيمة النتيجة).
  E2E: الحدّ `None` و`_next_offset` `None` و`update_is_processed` False.
- **Test B — فشل `/users/me`:** جلب الشات بينجح لكن `/users/me` يفشل (5xx/429/مهلة/انقطاع) ⇒
  `authorize_conversation_detailed` بتحفظ الاستثناء ⇒ `failed_transient` (مش `explicitly_ignored`)،
  غير مؤهّل. E2E: الحدّ و`_next_offset` مايتقدّموش.
- **الاختبارات الجديدة:** 17 (28 ⇒ **45** في ملف F1).
- **إثبات طفرة (نسخة مؤقتة خارج المستودع):** (A) شيل تصنيف الفشل التشغيلي ⇒ **30 فشل**؛
  (B) إرجاع `_safe_edit` ليبلع الخطأ ⇒ **2 فشل**؛ (C) تسجيل `explicitly_ignored` **قبل** عرض
  رسالة الخطأ ⇒ **17 فشل** (منها اختبارات Test A الجديدة) — إثبات إن المسار الكاذب مكشوف.
- **البوابة:** pytest **2586 passed**؛ node **219 pass**؛ pyflakes exit 0؛ bandit High 0؛ pip_audit clean.
- **مفيش** تغيير في `bot/handlers.py` (sha256 `da589518…b748` كما هو) ولا ADR ولا Stage 2/3. مفيش commit/push.

---

# PROGRESS — OHB2-PLAN01-STAGE5-FORMAL-CLOSURE-AND-PLAN-RECONCILIATION (2026-11-11)

## Goal
إغلاق Stage 5 رسميًّا عبر **مسار UNKNOWN الصريح** في الخطة الأصلية، ومصالحة حالة الخطة الكاملة —
**توثيق فقط**، بلا اختراع لمعنى SW-02.

## Source
نصّ خطة `OHB2-PLAN-01-TELEGRAM-ACK-AND-DELIVERY-RELIABILITY` **مُزوَّد من صاحب المشروع** (خارج المستودع).
شرط الإغلاق (§6): «تم حسم SW-02 بدليل أو إبقاؤه صراحةً UNKNOWN مع مالك ومصدر مطلوب».

## Result
- **Stage 5:** `CLOSED_WITH_EXPLICIT_UNKNOWN — SOURCE REQUIRED` (تفاصيله في «### Stage 5 / SW-02» أعلى الملف).
- **حالة الخطة الكلية:** `COMPLETED_WITH_EXPLICIT_DEFERMENTS` (الجدول في «## حالة الخطة النهائية» أعلى الملف).
- **P0:** `BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION` (بلا تغيير، غير منفَّذ).
- **SW-02:** غير منفَّذ/غير مُصلَح/غير مُجتاز — مُغلَق صراحةً كـ UNKNOWN؛ يحتاج مصدرًا موثوقًا.

## Files changed (documentation only)
- `.agent/PROGRESS.md` فقط (هذا القسم + قسم «حالة الخطة النهائية» + تفاصيل الإغلاق في قسم Stage 5).

## Verification
- SW-02: **0** إشارة في كود/اختبارات/docs (فقط في هذا الملف). مفيش ملف اختبار `test_sw02*`.
- ADR: مفيش قسم حالة خطة مناسب ⇒ **لم يُعدَّل** (مفيش تكرار/تضارب).
- مفيش ادّعاء تنفيذ لـ P0/SW-02. Stages 2/3/4 بلا تخفيض. مفيش تعديل كود/اختبارات/مخطط.

## Safety
مفيش commit/push/PR/merge/نشر/نداءات إنتاج/وصول أسرار. الشجرة محفوظة كما هي + تعديل توثيقي واحد.

---

# PROGRESS — OHB2-P0-ATTACHMENT-WORKFLOW-REOPEN-AND-SECURE-COMPLETION (2026-11-12)

## Goal
إعادة فتح P0 (سير عمل المرفقات) والتحقّق من إمكانية تنفيذه **بأمان** قبل أي كود. P0 هو النطاق
الوحيد المصرَّح به في هذه المهمة.

## Baseline (متحقَّق منه)
- الفرع `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4`؛
  `origin/main` = `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`.
- بوابة الأساس (قبل أي تعديل): pytest **2586 passed** (72 warnings)؛ pyflakes **exit 0**؛ bandit **High 0**.

## Feasibility gate — أعيد تشغيله مقابل الواجهة الحالية (مصادر عامة فقط، مفيش اعتماد/نداء إنتاج)
- **Cloud V1** (`app.all-hands.dev/openapi.json` **1.87.1**، 242 مسارًا): **مفيش رفع** (`upload`=0،
  `multipart`=0، `format:binary`=0)؛ مسارات الملفات **قراءة فقط**؛ `send-message` بيحمل
  `TextContent|ImageContent` بس (مفيش نوع ملف عام).
- **Agent Server** (`docs.openhands.dev/openapi/agent-sdk.json` **0.1.0**، 40 مسارًا): الرفع الوحيد
  `POST /api/file/upload/{path}` (multipart) — **مفتاح `X-Session-API-Key` واحد شامل** (نفس المفتاح
  يوصل `POST /api/bash/execute_bash_command`)، **مفيش عزل مسار** (بس `is_absolute()`)، **مفيش سقف حجم**،
  و**مفيش مصدر موثوق** لـ `conversation_url`.

## Verdict
**`BLOCKED — SECURE OPENHANDS UPLOAD CAPABILITY NOT ESTABLISHED`.** الحاجزان B1 (مفيش اعتماد محدود
الصلاحية) وB2 (مفيش أصل موثوق) **مُعاد التحقق منهما** ⇒ **مفيش تنفيذ**. الحالة `fail-closed` قائمة
(الرفض الآمن للمرفقات زي ما هو). P0 **مش DONE/PASS/IMPLEMENTED/CLOSED**.

## Files changed (documentation only — مفيش كود/اختبارات/مخطط)
- `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md`: تحديث رأس الحالة إلى r5 + قسم §27
  (إعادة التحقق + القرار + الأدلة المطلوبة لفتح الحاجز). §1–§26 محفوظة.
- `.agent/PROGRESS.md`: هذا القسم.

## Safety
مفيش commit/push/PR/merge/نشر/نداءات إنتاج/وصول أسرار/تغيير مخطط. الملفات الموجودة مسبقًا محفوظة.

---

# PROGRESS — OHB2-P0-OPENHANDS-SECURE-UPLOAD-CAPABILITY-INVESTIGATION-AND-UPSTREAM-SPEC (2026-11-12)

## Goal
تحقيق + مواصفة لقدرة OpenHands المطلوبة لفكّ حجب P0 (رفع ملف إلى شات موجود بأمان، بلا منح البوت
صلاحيات Agent Server غير المقيّدة). **تحقيق ومواصفة فقط — مفيش تنفيذ** (upstream أو OpenHandBot).

## Baseline (متحقَّق منه)
- الفرع `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4`؛
  `origin/main` = `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`.

## إعادة تحقق المصادر الحالية (public فقط، مفيش اعتماد/نداء إنتاج)
- **Cloud V1** `openapi.json` v**1.87.1** (242 مسارًا): مفيش رفع (`multipart`=0، `binary`=0)؛
  مسارات الملفات قراءة فقط؛ `send-message` = `anyOf[TextContent, ImageContent]`.
- **Agent Server** `agent-sdk.json` v**0.1.0** (40 مسارًا): الرفع الوحيد `POST /api/file/upload`
  (multipart `file`، query `path`) — مفتاح `X-Session-API-Key` **واحد على مستوى الخادم** (نفس المفتاح
  يوصل `POST /api/bash/execute_bash_command`)، **مفيش عزل مسار** (بس `is_absolute()`)، **مفيش سقف حجم**.
- **`conversation_url`**: مبني من `runtime['url']` عبر `exposed_urls` (path-mode/subdomain-mode) ⇒ أصل
  غير مستقر/غير موثّق ⇒ **مفيش allowlist موثوق**.
- **جديد (هذه المهمة):** واجهة OpenHands الرسمية (GUI) بتعمل رفع مرفقات فعلاً عبر **نفس** نقطة
  Agent Server و**نفس** `session_api_key` (وسم prompt بمسار النص + صور base64). يعني القدرة موجودة
  على مستوى المنتج لكن **الاعتماد غير مقيّد** ⇒ الفجوة upstream في التفويض/المعمارية مش في غياب endpoint.

## Verdict
**`PARTIALLY COMPLETE — UPSTREAM CAPABILITY OR MAINTAINER DECISION REQUIRED`.** صُمِّمت قدرة آمنة
(§5 في المستند) لكنها **غير موجودة اليوم** وتحتاج تغيير upstream + قرار maintainer. **P0 مش مكتمل.**

## Deliverable
- `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` (جديد): ملخص تنفيذي، تدقيق القدرة
  الحالية + المصادر، حدود الـ API، مقارنة 5 بدائل، عقد الـ API الموصى به (Cloud-hosted scoped upload op
  + status endpoint)، threat model، خطة upstream، عقد تكامل OpenHandBot، معايير القبول، أسئلة مفتوحة، مراجع.

## Files changed (documentation only — مفيش كود/اختبارات/مخطط/سلوك)
- `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` (جديد).
- `.agent/PROGRESS.md` (هذا القسم).

## Safety
مفيش commit/push/PR/merge/نشر/نداءات إنتاج/وصول أسرار/تغيير سلوك الرفض. الملفات الموجودة مسبقًا محفوظة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-UPSTREAM-PROPOSAL-INDEPENDENT-ADVERSARIAL-REVIEW (2026-11-11)

## Goal
مراجعة عدائية مستقلة (read-only) للمقترح `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md`:
هل تصميمه/أدلته/ادعاءاته الأمنية/صحة المواصفة upstream صحيحة؟

## Verdict
**PASS_WITH_MAJOR_FINDINGS — REVISION REQUIRED.** الإطار (المشكلة/الحاجة لتفويض مقيّد + حلّ وجهة على
الخادم + حدود حجم/نوع + مصالحة) **سليم**، لكن **تدقيق القدرة ناقص ماديًّا**.

## Findings (مختصر)
- **F1 (MAJOR):** المقترح بيقول «مفيش عزل مساحة عمل» — **غير صحيح**: عند SHA المثبَّت فيه مسار **مربوط
  بالشات ومحصورة في مساحة العمل**: `POST /api/conversations/{runtime_conversation_id}/file/upload`
  (من `runtime_router.py::create_runtime_router` + `bind_local_conversation_runtime`، بيتفرض
  `resolve().is_relative_to(workspace_root)` وإلا **422**). المسار القديم `/api/file/upload` فعلًا غير
  محصور. ⇒ §3 (B/C) مُبالغ فيهما و§7.1/§7.4 بيطلبوا بناء موجود أصلًا.
- **F2 (MAJOR):** مواصفة الـ docs export قديمة ومتناقضة: `agent-sdk.json` بيعرض
  `POST /api/file/upload/{path}` (path param) بينما المصدر عند الـ SHA المثبَّت `@file_router.post("/upload")`
  (query param) — وكمان عند الوسوم `v1.58.1`/`v1.62.0`. الشكل `/{path:path}` موجود عند `v1.10.0` فقط.
  الـ export كمان **ناقص** `capabilities` ومسارات runtime-scoped و`/api/auth/workspace-session` و`/hooks`.
- **F3 (MODERATE):** جدول الفجوات §3 بيبالغ: B/C = PARTIAL مش NO (الحصر موجود على المسار المقيّد).
- **F4 (MODERATE):** §2.2 «بس نداءي runtime» غلط — فيه كمان `GET …/file`, `/files`, `/download`.
- **F5/F6/F7 (LOW/INFO):** الـ SHAs المثبَّتة == main الحالي (متحقَّق)؛ ادعاءات securitySchemes صحيحة؛
  §6/§8 قويّان ويجب الحفاظ عليهما.

## Files changed (documentation only — مفيش كود/اختبارات/سلوك)
- `docs/reviews/OHB2-P0-SECURE-UPLOAD-UPSTREAM-PROPOSAL-INDEPENDENT-ADVERSARIAL-REVIEW.md` (جديد).
- `.agent/PROGRESS.md` (هذا القسم).

## Safety
مفيش commit/push/PR/merge/نشر/نداء إنتاج/وصول أسرار/تعديل على المقترح نفسه. كل الأدلة من مصادر عامة
وإعادة استنتاج مستقلة. الملفات الموجودة مسبقًا محفوظة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-EVIDENCE-CORRECTION-AND-REVISION (2026-11-11)

## Goal
تصحيح أدلّة المقترح `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` ومراجعته
(إصدار **r2**) اعتمادًا على نتائج المراجعة العدائية المستقلة (`PASS_WITH_MAJOR_FINDINGS — REVISION
REQUIRED`، findings **F1–F4**). التمييز الدقيق بين **ما هو موجود فعلًا** و**ما هو مقترح**.
**توثيق فقط — مفيش كود/اختبارات/مخطط/سلوك.**

## Baseline (متحقَّق منه)
- الفرع `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4`؛
  `origin/main` = `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`.
- الشجرة الأساسية (لازم تُحفظ): modified `.agent/PROGRESS.md`, `bot/handlers.py`,
  `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md`,
  `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md`؛ untracked المقترح + المراجعة + ملفَّي اختبار.

## إعادة التحقق من الأدلة (public فقط، مفيش اعتماد/نداء إنتاج)
- الـ SHAs المثبَّتة **== main الحالي**: SDK `9f7d5cb1…`، sandbox-server `43e91604…`، OpenHands `a8aaf681…`.
- `runtime_router.py::create_runtime_router` ⇒ prefix `/conversations/{runtime_conversation_id}` +
  `Depends(bind_local_conversation_runtime)` (يفرض `resolve().is_relative_to(workspace_root)` وإلا **422**).
- `conversation_registry.py::add_execution_routes` ⇒ `include_router(create_runtime_router())`؛ `api.py`
  بيركّب `file_router` (قديم، host-level) + `add_execution_routes` (مقيّد) تحت **نفس** `check_session_api_key`.
- `file_router.py` ⇒ `@file_router.post("/upload")` بـ **query** `path`؛ `_upload_file` بيفرض `is_absolute()` بس.
- `tests/agent_server/test_runtime_router.py` ⇒ دليل تنفيذي (422/401/400 + `conversation_runtime_routes_v1`).
- Cloud live `openapi.json` **1.87.1** (242 مسارًا): `/file`, `/files`, `/download`, `/git/changes`,
  `/git/diff` **قراءة/تنزيل فقط** — مفيش رفع. `_get_agent_server_context` + `_proxy_git_runtime_call`
  = قفزة runtime من جهة الخادم (مفتاح الرمل مش بيتسرّب للمتصل).
- docs export `agent-sdk.json` **0.1.0** (40 مسارًا): شكل قديم `POST /api/file/upload/{path}` **يناقض**
  المصدر؛ **ناقص** مسارات runtime-scoped و`/api/auth/workspace-session` و`/hooks` و`capabilities`.

## ما اتصحّح في المقترح (r2) — خرائط F1–F4
- **F1:** التمييز بين **قديم غير محصور** `POST /api/file/upload` و**مربوط-بالشات ومحصور**
  `POST /api/conversations/{runtime_conversation_id}/file/upload`؛ الفجوة أعيدت صياغتها كـ
  *تفويض مقيّد + حلّ وجهة على الخادم + حدود + مصالحة*، مش «غياب حصر». (§1/§2.3/§3/§4/§5.1/§7/§7.7)
- **F2:** تنزيل docs export من «مرجع موثوق» لـ «لقطة محتملة القدوم»، والاعتماد على **المصدر** عند الـ SHA.
- **F3:** إعادة كتابة جدول فجوات §3 ليفصل **موجود** (حصر مساحة العمل/ربط الشات) عن **مفقود** (A/B/C/D/E).
- **F4:** تصحيح «بس نداءي runtime» ⇒ `/file`, `/files`, `/download`, `/git/changes`, `/git/diff`.
- **إضافات:** §7.0 (أدنى تغييرات upstream + خريطة إعادة استخدام، بإجابة 7 أسئلة إعادة التقييم)؛
  تعليم حدود §5.7 كـ **مبدئية + غير متّسقة داخليًا**؛ ملاحظة «لازم تفضل خضراء» في §10.1؛
  hashes + caveats في §11؛ قسم **§13 r2** في سجل المراجعات. **التصميم والمتطلبات الأمنية (§5/§6/§8/§9) محفوظة.**

## Files changed (documentation only)
- `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` (تحرير في المكان — r2؛ الملف لسه untracked).
- `.agent/PROGRESS.md` (هذا القسم).

## Verification
- المقترح: 872 سطرًا؛ 13 قسمًا سليمة؛ مفيش بقايا ادعاءات r1 («no confinement»، «only two runtime calls»).
- مقارنة مراجعة↔مقترح: كل بنود §5 «Required revisions» الخمسة مُعالَجة.
- البوابة **لم تُعَد** لأن التغيير **توثيقي فقط** (لا كود/اختبار) — البوابة الحالية **2586 passed**،
  pyflakes exit 0، bandit High 0 (كما في قسم F1-LOW-COVERAGE-CLOSURE أعلاه).

## Safety
مفيش commit/push/PR/merge/نشر/نداء إنتاج/وصول أسرار/تعديل كود/تغيير سلوك. الشجرة الأساسية محفوظة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R2-INDEPENDENT-ADVERSARIAL-REVIEW (2026-11-11)

## Goal
مراجعة عدائية مستقلة (**read-only**) لإصدار **r2** من المقترح
`docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md`: هل هو دقيق تقنيًّا، متّسق
داخليًّا، آمن، وجاهز لموافقة المالك النهائية؟ **مفيش تنفيذ، مفيش تعديل للمقترح، مفيش مراجعة r1 مُعدّلة.**

## Verdict
**`PASS_WITH_NOTES`** — r2 جاهز لموافقة المالك كطلب upstream. **PASS هنا = جاهزية للموافقة فقط،
مش** يعني إن P0 اتنفّذ (P0 لسه غير منفّذ).

## Baseline (متحقَّق منه)
- الفرع `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4`؛
  `origin/main` = `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`.
- الـ SHAs المثبَّتة **== main الحالي** (SDK `9f7d5cb1…`، sandbox-server `43e91604…`، OpenHands `a8aaf681…`).
- كل الـ hashes في §11 من المقترح أُعيد اشتقاقها و**طابقت** (agent-server، sandbox-server، GUI، SDK، TS، Cloud، docs export).

## F1–F4 (إعادة تحقق مستقلة)
- **F1 ✅ مُصحّح:** المسار المقيّد `POST /api/conversations/{runtime_conversation_id}/file/upload`
  مسجَّل عبر `create_runtime_router` + `bind_local_conversation_runtime` (422 لو خارج
  `workspace_root`). **دقّة مهمة:** الحصر يُطبَّق على **بارامتر الطلب** `path` بالحل (`resolve()`)،
  **مش** حارس بعد الحل على الكتابة — `_upload_file` بيعمل `open(...,"wb")` بلا `O_NOFOLLOW`/`O_EXCL`
  ⇒ symlink/TOCTOU قائم. المقترح **ما يساويش** الحصر بأمان كامل. الـ GUI بيستخدم المسار المقيّد فعلًا.
- **F2 ✅ مُصحّح:** docs export `agent-sdk.json` (0.1.0، 40 مسارًا) قديم: شكل `/{path}`، `securitySchemes=None`،
  ناقص `capabilities`/`workspace-session`/المسارات المقيّدة. المصدر عند الـ SHA يحكم. SHAs دقيقة.
- **F3 ✅ مُصحّح:** A=NO، B=PARTIAL، C=PARTIAL، D=NO، E=PARTIAL — أُعيد اشتقاقها من المصدر (مفيش
  middleware/سقف حجم؛ مفيش نوع/عدّ؛ مفيش op id/status).
- **F4 ✅ مُصحّح:** Cloud 1.87.1 = `GET …/file`, `/files`, `/download`, `/git/changes`, `/git/diff`
  (**قراءة فقط**)؛ `multipart`=0، `binary`=0؛ `form-urlencoded` = 5 مسارات `/oauth/*` بالظبط.

## تحقيق ImageContent (إضافي)
- `ImageContent = {type:"image", image_urls: list[str], cache_prompt}` (SDK `message.py`).
- **صور فقط** عبر **data URLs** (base64)، مفيش رفع ملف ثنائي عام؛ الملفات غير الصورية تُرفع للمساحة منفصلة.
- حدود **من جهة العميل** بس (3MB/ملف + 3MB إجمالي)؛ مفيش سقف عند الخادم. مربوط بنفس الشات (send-message).
- **مفيش** op id/reconciliation، ومش مؤكَّد إنه يترسّخ كمرفق. ⇒ **مش بديل لـ P0** (ملفات متعدّدة + دفعة 15 دقيقة).

## تحقيق عدم تطابق live Cloud مع المصدر (إضافي)
- **R2-1 (MEDIUM):** مسار `GET …/{id}/files` موجود في **`OpenHands/enterprise`**
  (`app_conversation_router.py`، `list_conversation_files`، sha256 `c43ed4f7…`) — superset من
  `sandbox-server` المثبَّت (`864bff55…`). يعني Cloud V1 بيتقدّم من **مستودع مختلف (أحدث)**، مش
  «build أحدث لنفس المستودع». **تأثيره: صفر** على الاستنتاج (enterprise مفيش فيه رفع؛ `/files` قراءة فقط).

## Design/security + P0 compatibility
- التصميم **سليم وقريب من الحدّ الأدنى**: بيستخدم الحصر/الربط الموجودين، وبيضيف 4 قطع ناقصة فقط.
- تحديات: confused-deputy/كشف اعتماد = محلول؛ TOCTOU/symlink = مطلوب `O_NOFOLLOW`+`O_EXCL`؛ cross-user/conv = مذكور؛ replay = `Idempotency-Key`.
- **R2-6 (MEDIUM):** انتقال «consumed» غير قابل للملاحظة كما هو موصوف (§5.9/§5.10) — لازم تعريف إشارة الاستهلاك.
- **R2-8/R2-9 (LOW):** `expires_at` ناقص من سكيما الحالة؛ `uploading` يمكن يكون غير قابل للوصول.
- **R2-4 (LOW):** واجهة `enterprise/frontend` القديمة لسه بترفع على `/api/file/upload?path=…` (سلوك قديم، يعزّز الحاجة للنطاق).
- **مصفوفة توافق P0:** كل المتطلبات مدعومة بالعقد المقترح؛ الفجوات تفاصيل مواصفة (مش عيوب تصميم).

## Deliverable
- `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R2-INDEPENDENT-REVIEW.md` (جديد).

## Safety
مفيش commit/push/PR/merge/نشر/نداء إنتاج/وصول أسرار/تعديل كود/تعديل المقترح أو مراجعة r1. الشجرة محفوظة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R3-FINDINGS-REMEDIATION (2026-11-11)

## Goal
ترقية المقترح `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` من **r2** إلى
**r3** بمعالجة نتائج المراجعة المستقلة r2 (R2-1…R2-9) + مراجعة ذاتية عدائية. **توثيق فقط — مفيش تنفيذ
P0، مفيش تغيير سلوك، مفيش كود/اختبارات/مخطط.**

## Baseline
- الفرع `openhands-workspace-3jrWkL2U5fdqzu2fVdxOcW`؛ HEAD `907b20de3fa6627795c14f29677e9f39c68e82f4`؛
  `origin/main` `a29164ff0e5fdc34e35af39b89ff5d8cfa324c3c`. المقترح r2 sha256 `f7aaefe8…9023b2`.
- أعيد التحقق من المصادر المثبَّتة: enterprise `3fac53df…` (router sha256 `c43ed4f7…`)،
  sandbox-server `43e91604…` (`864bff55…`)، SDK `9f7d5cb1…` (`file_router 13f0cae7…`)،
  Cloud 1.87.1 (`0086b0b0…`, multipart=0)، enterprise frontend `0a0b80c6…`.

## Remediation (Phase 2)
- **R2-1 (MEDIUM):** §2.1/§2.2/§11 — المصدر الحقيقي لـ Cloud V1 هو **`OpenHands/enterprise`** (superset
  من sandbox-server، **مستودع مختلف أحدث**، مش build أحدث لنفس المستودع)؛ الاستنتاج «مفيش رفع» سليم.
- **R2-6 (MEDIUM):** §5.9.1 جديد — تعريف **`consumed_at`** كـ marker دائم مملوك للـ Cloud attachment
  service، يُضبط لما مسار `send-message` عند Cloud **يقبل الرسالة بشكل دائم**؛ يوضّح المعنى (≠ نجاح
  الرفع ≠ التسليم)، الدوام، قاعدة الكراش (unconfirmed ⇒ not consumed ⇒ مفيش حذف مبكر)، والتفاعل مع
  المهلة/النص المتأخر/النتائج الغامضة/تليجرام.
- **R2-8 (LOW):** §5.9 — إضافة **`expires_at`** لسكيما الحالة (UTC ISO-8601، ثابت عند القبول، لا يُمَدّ،
  وقاعدة terminal بعد الانتهاء + derivation-on-read).
- **R2-9 (LOW):** **إزالة `uploading`** من نموذج الحالات (`accepted|stored|rejected|failed|expired`)؛
  التبرير + شرط إعادة الإدخال (Q13).
- **R2-4 (LOW):** §5.13 جديد — ملاحظة توافق الـ enterprise/frontend القديم (`/api/file/upload?path=…`):
  coexist، خارج النطاق، غير مكافئ للعملية الآمنة.
- **R2-2 (MEDIUM):** §2.2/§4 — `send-message` عند Cloud بيعمل الـ hop server-side فعلًا.
- **R2-7 (LOW):** §5.7 — ملاحظة رؤية الملفات المؤقتة.
- تحديثات متسقة: §5.5، §5.10، §7.5، §8.1 (I12/S7)، §9 (معيار 7b)، §10.1 (اختبارات الحالة/الاستهلاك)،
  §11، §12 (Q5/Q6 + Q12/Q13)، §13.

## Self-review (Phase 4)
`docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R3-SELF-REVIEW.md` — مراجعة ذاتية عدائية على 8 محاور
(فقد دفعة، consumed كاذب، سباق الانتهاء، إعادة محاولة مكررة، حالة غير قابلة للملاحظة، حذف مبكر،
متطلب أمني غير محدَّد، ادّعاء قدرة غير مدعوم). كل المحاور أُغلقت على مستوى العقد، والمخاطر المتبقية
(A–H) موثَّقة كقرارات مالك (Q3/Q5/Q7/Q10/Q11/Q12/Q13) — مفيش افتراض صامت.

## Deliverables
- `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md` (r3، في المكان).
- `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R3-SELF-REVIEW.md` (جديد).

## Verdict
**READY_WITH_EXPLICIT_OPEN_QUESTIONS** (المقترح جاهز لموافقة المالك مع قرارات مفتوحة موثَّقة).
**P0 غير منفّذ.**

## Safety
مفيش كود/اختبارات/مخطط/تغيير سلوك؛ مفيش نداء إنتاج/أسرار؛ مفيش commit/push/PR/merge/نشر؛ الشجرة محفوظة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R4-CRITICAL-GAP-REMEDIATION

## Goal
مراجعة المقترح r3 → r4 ومعالجة **كل** نتائج المراجعة العدائية المستقلة
(`docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R3-INDEPENDENT-ADVERSARIAL-REVIEW.md`، الحكم
`NEEDS_REVISION`). إنشاء وثيقة r4 جديدة (بدون مسّ هوية r3). **بدون تنفيذ P0.**

## Acceptance criteria
1. كل نتيجة (H-1، M-1…M-5، L-1…L-4، I-1) مُعالَجة وموثّقة في المقترح.
2. H-1: عقد كامل يوضّح كيف يصبح المحتوى **قابلًا للقراءة من الوكيل** (resolve → materialize → مسار
   مقروء → دليل قراءة/استيعاب).
3. لا يُضعَّف أي متطلّب أمني/صف في نموذج التهديد/أي ثابت P0 (I1–I13)؛ إضافة I14.
4. المقترح متّسق داخليًا (جداول/أسوار) و§13 يحمل صف r4.
5. مراجعة ذاتية عدائية لـ r4 (`docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R4-SELF-REVIEW.md`).
6. قراءة-فقط على مستوى الإنتاج: فقط المقترح (r3→r4) + وثيقة المراجعة الذاتية أُنشئت/عُدّلت.

## Done
- **H-1 (HIGH):** §5.14 جديد (فحص آليات موجودة = لا شيء يكفي؛ تصميم A = materialization داخل
  الـ workspace بمسار `delivered_path` مُولَّد من الخادم؛ مقارنة A/B/C/D؛ جدول إجابات H-1 الإلزامي).
  حالة terminal جديدة **`delivered`** (§5.9) بدليل قراءة/استيعاب من سجل أحداث agent-server.
  عقد التسليم = **قدرة upstream جديدة** (قرار مالك Q14).
- **M-1:** §8.3 جديد (ترتيب الدوام + 7 نوافذ كراش) + §8.1 I13 + §8.2 S3/S10.
- **M-2:** تصحيح §2.2/§5.9.1 — `send-message` = proxy رفيع بلا كتابة سحابية دائمة؛ §5.15 U-2.
- **M-3:** §5.10 حذف مبني على الدليل (`delivered`/`expires_at`) لا `consumed_at`؛ I12؛ T-19.
- **M-4:** §5.16 جديد (client_operation_id + صف عملية قبل staging)؛ §5.4/§5.5/§5.6/§5.8.
- **M-5:** §8.4 جديد (مهلة الدفعة client-side؛ لا مفهوم دفعة على الخادم)؛ §5.9؛ §5.15 U-5.
- **L-1…L-4، I-1:** §5.9/§5.9.1/§5.10/§5.13/§8.4/§5.15 U-6.
- نموذج التهديد: صفوف **T-16…T-20**. المعايير: **7b (مصحّح)/7c/11**. الأسئلة: **Q5 مُوسَّع، Q11/Q12/Q13
  محدَّثة، Q14–Q17 جديدة**. §11 (حالات/تحفظات d–g) + §13 (صف r4).

## Verification
- فحص البنية: `lines=1509 | fences even: True | tables=20 | inconsistent: 0` (المقترح)؛
  `lines=114 | fences even: True | tables=2 | inconsistent=0` (المراجعة الذاتية).
- إعادة تحقق الأدلة: `send-message` proxy رفيع؛ `Message.content: Sequence[TextContent|ImageContent]`؛
  `ImageContent.image_urls`؛ إلحاق الحدث في `event_service.send_message` (خطوة دائمة على agent-server).

## Not implemented / out of scope
- **P0 غير منفّذ.** لا كود/مخطط/سلوك. عقد التسليم (§5.14) **قدرة upstream جديدة مقترحة**، ليست موجودة.

## Assumptions / decisions
- عقد التسليم = تصميم A (materialization) **موصى به** لكنه **قرار مالك** (Q14).
- fallback آمن لو تعذّر دليل القراءة: الاستبقاء حتى `expires_at` (Q16).
- r4 = مراجعة على نفس ملف المقترح (r3→r4) كما يطلبه المهمة؛ هوية r3 محفوظة في §13 + إشعار r4.

## Verdict
**READY_WITH_EXPLICIT_OPEN_QUESTIONS** — كل نتائج r3 مُعالَجة كعقود موثّقة؛ مراجعة عدائية مستقلة
لـ r4 **مطلوبة** قبل الاعتماد. **P0 غير منفّذ.**

## Safety
لا commit/push/PR/merge/نشر؛ لا نداء إنتاج/أسرار؛ الشجرة غير المتعلقة محفوظة كما هي.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R5-REVIEW-FINDINGS-REMEDIATION

## Goal
ترقية المقترح r4 → r5 بتطبيق **كل** التصحيحات المطلوبة من المراجعة العدائية المستقلة لـ r4
(`docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R4-INDEPENDENT-ADVERSARIAL-REVIEW.md`، الحكم
`NEEDS_REVISION`، §12). **توثيق فقط — بدون تنفيذ P0، بدون كود/مخطط/سلوك.**

## Acceptance criteria
1. كل التصحيحات الثمانية في §12 من مراجعة r4 مُطبَّقة على المقترح.
2. H-1a: دليل `delivered` = قراءة **ناجحة** (F6) وليس محاولة (F4).
3. H-1c: إعادة تأطير "قدرة جديدة" إلى "جزئيًا composable، جزئيًا جديدة" مع ذكر البدائل الدائمة الموجودة.
4. M-2-res: تعريف واحد متّسق لـ `consumed_at` (§5.9.1 = §7.5).
5. S-1: لا تناقض §5.5/§5.9 (`accepted` داخلي فقط، لا يُرجَع أبدًا).
6. M-3b: قاعدة استرجاع واحدة لكل أثر (§5.10 = §5.9).
7. M-4b: `client_operation_id` **إلزامي** + نطاق فرادة + سياسة تكرار الحمولة.
8. H-1b/S-2/S-3: ربط `delivered_path` بجذر الـ workspace المقيّد؛ حد التكامل (outbox نصّي فقط)؛
   ضمانات الملفات (نشر ذرّي، صلاحية قراءة، تنظيف الكتابة الجزئية).
9. لا يُضعَّف أي متطلّب أمني/صف تخفيف/أي ثابت P0؛ §13 يحمل صف r5؛ المقترح متّسق (جداول/أسوار).
10. قراءة-فقط إنتاجيًا: تعديل المقترح فقط + PROGRESS/الذاكرة.

## Done
- **H-1a (MEDIUM):** §5.14.0 جديد (سبع حقائق دورة حياة F1–F7، لا تُخلَط) + إعادة كتابة §5.14.2 خطوة 6
  (`delivered` ⇔ F2/F3 + **F6**: `ObservationEvent` مترابطة بـ `action_id`/`tool_call_id` مع
  `ActionEvent` يسمّي `delivered_path` ونتيجة **غير خطأ**؛ `AgentErrorEvent` ⇒ ليس delivered؛ F7 غير
  مُنمذَج). حُدِّثت §5.9/§7.5/§10.1/§10.2/§8.1 (I12/I14)/§9 (7c)/§6 (T-18/T-19).
- **H-1c (LOW):** §5.14/§5.14.1/§5.15/§11(e) أُعيد تأطيرها: المكوّنات الموجودة الدائمة
  (`pending-messages`، `events/search`، قفزة runtime، الكتابة المقيّدة) مقابل المكوّنات الجديدة
  (عملية المرفق، materialization، تفويض التسليم، قاعدة القراءة الناجحة). صف "Status" في §5.15 (U-1…U-9).
- **M-2-res (MEDIUM):** §5.9.1 أُعيد كتابته بتعريف **واحد** لـ `consumed_at` (علامة استلام رسالة،
  تُضبط فقط على استلام **دائم**؛ لا يضبطها `send-message` الرفيع)؛ أُزيل تناقض §7.5.
- **S-1 (MEDIUM):** §5.5/§5.9: staging متزامن داخل طلب الإنشاء؛ الإنشاء الناجح يُرجع **`stored`**؛
  `accepted` داخلي ولا يُرجَع.
- **M-3b (LOW):** §5.10 أُعيد كتابته كقاعدة لكل أثر (على `delivered` يُسترجع **staging** فقط؛ النسخة
  المُسلَّمة تبقى)؛ سُحِب نص r4.
- **M-4b (LOW):** `client_operation_id` **إلزامي** (UUID)، فرادة `(principal, conversation_id)`،
  نفس المفتاح+نفس الحمولة ⇒ نفس العملية، مختلف ⇒ **409 `client_operation_id_conflict`** (§5.4/§5.8/§5.16؛
  صف T-21 جديد).
- **H-1b/S-2/S-3 (LOW/INFO):** §5.14.2 خطوة 5 (مسار نسبي للجذر المقيّد)؛ §8.3 (حد التكامل: outbox نصّي
  فقط؛ U-9 جديد)؛ §7.4 (نشر ذرّي `os.replace`، صلاحية mode/owner، تنظيف جزئي، عزل عبر المحادثات).
- إضافي: §5.11 (`attachment.row_created` + `attachment.read_confirmed`)؛ §9 (7b/7c)؛ §10.1/§10.2؛ §11
  (مصادر r5 + تحفظات d/e/f/h)؛ §12 (Q5/5c/Q11–Q17)؛ §13 (صف r5).

## Verification
- بنية المقترح: `lines=1840 | fences=6 (متساوٍ) | tables=23 | inconsistent=0` (مع احتساب الأنابيب المُهرَّبة).
- `sha256` للمقترح r5: `6008c3ab44149b4a4cd9988fb9760752a92b9c38caf86672557f133341227085`.
- تغطية تصحيحات §12: 1→H-1a، 2→M-2-res، 3→S-1، 4→M-3b، 5→M-4b، 6→H-1b، 7→H-1c، 8→S-2/S-3. ✅
- إعادة تحقق الأدلة (r5، read-only في `/tmp/r4review`): `pending_message_router.py` +
  `pending_message_service.py` (StoredPendingMessage + `db_session.commit()`)؛ `event_router.py` +
  `event_service_base.py` + `filesystem_event_service.py` (`/conversation/{id}/events/search`).

## Not implemented / out of scope
- **P0 غير منفّذ.** لا كود/مخطط/اختبار/سلوك. لا test suite (مهمة توثيقية).
- بقايا المراجعة غير القابلة للحل: فرق r3→r4 بايتي غير قابل للتحقق؛ commit `enterprise` المنشور غير
  قابل للتحقق؛ صلاحية قراءة الملف المُسلَّم (mode/owner) غير مثبتة (موثّقة كـ UNVERIFIED).

## Assumptions / decisions
- تصميم التسليم A موصى به لكن قرار مالك (Q14). `delivered` يحتاج قراءة ناجحة؛ fallback الاستبقاء حتى
  `expires_at` لو تعذّر الدليل (Q16).
- `consumed_at` يُضبط عبر المسار الدائم `pending-messages` اليوم (composable) أو خطوة دائمة على
  `send-message` (عمل جديد) — قرار مالك (Q15).

## Verdict
**READY_WITH_EXPLICIT_OPEN_QUESTIONS** — كل تصحيحات §12 الثمانية مُطبَّقة كعقود متّسقة؛ مراجعة عدائية
مستقلة لـ r5 **مطلوبة** قبل الاعتماد. **P0 غير منفّذ.**

## Safety
لا commit/push/PR/merge/نشر؛ لا نداء إنتاج/أسرار؛ الشجرة غير المتعلقة (بما فيها `bot/handlers.py`
ووثائق أخرى) محفوظة كما هي؛ لم يُعدَّل سوى ملف المقترح + PROGRESS/الذاكرة.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R5-INDEPENDENT-ADVERSARIAL-REVIEW

## Goal
مراجعة عدائية مستقلة **بسياق جديد** للمقترح r5 (`docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md`، sha256
`6008c3ab44149b4a4cd9988fb9760752a92b9c38caf86672557f133341227085`) + إعادة جلب/إعادة تجزئة المصادر العامة
بشكل مستقل. **قراءة-فقط بالكامل** — بلا نداءات إنتاج/أسرار/اعتمادات، وبلا أي تعديل على المقترح أو المراجعات السابقة.

## Acceptance criteria
1. إعادة جلب المصادر المثبّتة (SDK SHA `9f7d5cb1…`, enterprise SHA `3fac53df…`) وإعادة تجزئتها.
2. التحقق من تصحيحات §12 الثمانية في مراجعة r4 مقابل نص r5.
3. تحديد أي مشكلات جديدة/متبقية مانعة (خصوصًا قاعدة دليل `delivered` F6).
4. إصدار حكم نهائي + كتابة ملف المراجعة + تحديث PROGRESS/الذاكرة.
5. حفظ كامل لحالة الشجرة (لا reset/clean/checkout/force/delete)؛ لا commit/push/PR/merge/نشر.

## Done
- قُرئ المقترح r5 كاملًا (1840 سطرًا) + مراجعة r4 المستقلة (§12) + مراجعتا r4/r5 الذاتيتان.
- أُعيد جلب وتجزئة كل ملفات المصدر الحاملة للحِمل (SDK + tools + enterprise + OpenAPI الحي 1.87.1).
- فُحصت التصحيحات الثمانية: **5 PASS كامل، 2 PARTIAL (#1→N-1، #3→N-2)، و#7 PASS مع تحفّظ (N-3)**.
- **N-1 (MEDIUM، جديد، مسنود بالمصدر):** قاعدة F6 «observation غير خطأ» **غير كافية** — أداة الطرفية
  تُرجع `TerminalObservation` **غير خطأ** لخروج غير صفري (`is_error` لا يُضبط إلا لحالات تفاعل/أوامر
  متعددة/طرفية مغلقة)، فالقراءة الفاشلة (`cat` لملف غير موجود) قد تُضبط `delivered` ⇒ استرجاع مبكر
  لنسخة staging (نفس صنف T-18/T-19). ملف المراجعة §N-1.
- **N-2 (LOW):** مثال §5.5 لا يزال يطبع `"state": "accepted"` رغم أن نصّ نفس القسم يقول إنه لا يُرجَع أبدًا.
- **N-3 (LOW):** مسار `pending-messages` يُفرَّغ **فقط عند بدء المحادثة** (`_process_pending_messages`
  في `live_status_app_conversation_service.py`، نداء وحيد بعد READY) — **ليس** بدائية استلام دائم لمحادثة
  جارية؛ المقترح يقدّمه كـ«التركيب الموصى به» دون ذكر هذا القيد.
- **N-4 (INFO):** §5.14.2 خطوة 5 تتيح `cat` كقارئ دون إشارة نجاح محددة (نفس جذر N-1).
- **N-5 (INFO):** ترويسة المقترح لا تزال تعرّف نفسها كـ r4 وتفتقد معرّف مهمة r5.
- أُنتج ملف المراجعة `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R5-INDEPENDENT-ADVERSARIAL-REVIEW.md`.

## Verification
- `sha256` (هذه الجلسة): المقترح r5 `6008c3ab…`؛ r5 self-review `67a7d1a5…`؛ r4 review `ce13bc94…`؛
  r4 self-review `0afa0a2c…`؛ r3 review `150ca104…`. كل تجزئات SDK/enterprise القابلة للتحقق تطابق §11.
- OpenAPI الحي: 242 مسارًا؛ `multipart`=0، `format binary`=0؛ `events/search` و`pending-messages` موجودان.
- `terminal_session.py`: `is_error=True` فقط عند 6 مواضع (تفاعل/فراغ/أوامر متعددة/مغلقة)؛ مسار
  `_handle_completed_command` يُرجع `exit_code` بلا `is_error`. `Observation.is_error` افتراضه `False`.

## Not implemented / out of scope
- **P0 غير منفّذ.** لا كود/مخطط/اختبار/سلوك. لم تُشغَّل اختبارات (مهمة توثيقية).
- غير قابل للتحقق: فرق r4→r5 بايتي (الملف غير متعقَّب، لا نسخة r4 على القرص/في Git) — استُبدل تحقّق دلالي.

## Assumptions / decisions
- اعتُمد تعريف «مانع» كما في المهام السابقة: أي شيء يمنع موافقة المالك أو يمنح `delivered` بلا دليل كافٍ.
- الحكم `NEEDS_REVISION` (لا `PASS_WITH_NOTES`): ملاحظة N-1 **مانعة** لأنها تمسّ قاعدة أمنية حاملة للحِمل.

## Verdict
**NEEDS_REVISION** — كل تصحيحات §12 الثمانية مُعالَجة، لكن قاعدة دليل `delivered` (F6) **غير كافية**
مسنودًا بالمصدر (N-1)، مع تبقيات N-2/N-3/N-4/N-5. **P0 غير منفّذ**، والملاحظات لا تخوّل تنفيذًا/نشرًا.

## Safety
قراءة-فقط: لم يُنشأ سوى ملف المراجعة؛ المقترح والمراجعات السابقة لم تُعدَّل (التجزئات ثابتة)؛ الشجرة
غير المتعلقة محفوظة؛ لا commit/push/PR/merge/نشر/تغيير فرع؛ لا نداءات إنتاج/أسرار/اعتمادات.

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R6-READ-EVIDENCE-AND-PRIMITIVE-CORRECTIONS (2026-11-11)

## Goal
دفع مقترح رفع المرفقات الآمن (P0) من **r5 → r6** عبر معالجة **توثيقية فقط** لملاحظات المراجعة
المستقلة r5 (الحكم `NEEDS_REVISION`؛ الملاحظات **N-1** (MEDIUM، مانعة) + **N-2/N-3** + **N-4/N-5**).

## Acceptance criteria
1. تصحيح قاعدة دليل القراءة بحيث **لا** يكفي `ObservationEvent` غير خطأ لضبط `delivered` (N-1).
2. إصلاح مثال §5.5 إلى `"state": "stored"` (N-2).
3. تصحيح ادّعاء «`pending-messages` بدائية استلام دائم» إلى **start-only** (N-3).
4. تسمية القارئ وإشارة نجاحه ورفض `cat` الطرفي (N-4).
5. تحديث ترويسة المستند إلى r6 وإضافة معرّفات المهام (N-5).
6. **لا إضعاف** لأي متطلّب أمني أو صف في نموذج التهديد أو ثابت P0؛ توثيق فقط.

## Done
- **N-1:** سُحبت قاعدة r5 («مراقبة غير خطأ مترابطة ⇒ نجاح»)؛ أُضيف **§5.14.0** بنموذج **ثماني الحقائق**
  (F1–F5، **F6a** مراقبة غير خطأ، **F6b** قراءة محتوى ناجحة، F7)، ونُصّ على أن **لا بدائية حالية تُثبت F6b**،
  وطُلب **إشارة قراءة مُهيكلة جديدة (U-3)** مع **عقد حقول** في §5.15؛ `delivered` **غير قابل للوصول** بدون U-3،
  والبديل الآمن هو الاحتفاظ حتى `expires_at` (**بدون** استرداد مبكر). حُدّثت §5.9/§7.5/§6/§8.1/§9/§10.1/§10.2/§5.10/§5.11/§4/§5.14.2/§5.14.4.
- **N-2:** مثال §5.5 أصبح `"state": "stored"` + ملاحظة صريحة؛ فُحصت كل الأمثلة.
- **N-3:** §5.9.1/§5.14.1/§5.15 U-2/§8.2 S7/§8.3/§2.2/§11/§12 Q12/Q15 تُصرّح بأن الطابور **يُفرَّغ عند البدء فقط**،
  وأن الاستلام الدائم لمحادثة **جارية** عمل **جديد** (U-2).
- **N-4:** §5.14.2 خطوة 5 تسمّي القارئ المُهيكل وإشارة U-3، وترفض `cat` الطرفي (رمز خروج غير صفري = قراءة فاشلة
  حتى لو `is_error == false`)، وتذكر أن `read_file` المُهيكل **ليس** أداة افتراضية.
- **N-5:** الترويسة تعرّف نفسها **r6** وتُدرج معرّفات r5/r6 والمراجعتين.
- أُنتج **مراجعة ذاتية** جديدة: `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R6-SELF-REVIEW.md`.

## Verification
- `sha256` (هذه الجلسة): المقترح **r5** `6008c3ab…` (مدخل) → **r6** `a02b9747…` (مخرج)؛ مراجعة r5 `4d5d7088…`.
- إعادة تحقق المصادر المثبّتة: `terminal_session.py` `72504a4d…` (`is_error=True` عند 6 مواضع فقط؛ مسار
  `_handle_completed_command` يُرجع `exit_code` بلا `is_error`)؛ `tool/schema.py` `76b4f42a…` (`is_error=False` افتراضًا)؛
  `file_editor/editor.py` `a1d735d4…` + `utils/constants.py` `a5b3f2bf…` (قصّ 16000)؛ `gemini/read_file/*` `893fd5d5…`/`2d5f81f2…`؛
  `sdk/tool/defaults.py` `357f005b…` (`("terminal","file_editor","task_tracker")`) + `tests/cross/test_default_tool_names.py` `3b406311…`؛
  `live_status_app_conversation_service.py` `9f4f1596…` (نداء وحيد لـ `_process_pending_messages`).
- لا اختبارات (مهمة توثيقية)؛ لا كود/مخطط/سلوك تغيّر.

## Not implemented / out of scope
- **P0 غير منفّذ** — لا كود/مخطط/اختبار/سلوك. U-3 وU-2 (الاستلام الدائم) متطلّبات **مقترحة** غير منفّذة upstream.
- غير قابل للتحقق: فرق r5→r6 بايتي (الملف غير متعقَّب، لا نسخة r5 محفوظة) — استُبدل تحقّق دلالي.
- بعض بارامترات النشر (صلاحية/ملكية الملف، توفّر `read_file` المُهيكل) تبقى **UNVERIFIED**.

## Assumptions / decisions
- عُرّف «مانع» كما في المهام السابقة: ما يمنح `delivered` بلا دليل كافٍ أو يمنع موافقة المالك.
- `delivered` **غير قابل للوصول** اليوم (لا U-3) — هذا **تقوية** لا إضعاف؛ البديل الآمن (احتفاظ حتى `expires_at`) لا يصرّح بأي قراءة ناجحة.

## Verdict
**DONE (توثيقيًا)** — كل ملاحظات r5 (N-1…N-5) مُعالَجة؛ قواعد دليل القراءة والاحتفاظ **أصبحت أشدّ**؛ **لا** إضعاف لأي متطلّب أمني/تهديد/ثابت P0. مراجعة مستقلة لـ r6 **مطلوبة** (ذاتية هنا).

## Safety
توثيق فقط: عُدّل المقترح + PROGRESS وأُضيف ملف مراجعة ذاتية؛ الشجرة غير المتعلقة محفوظة؛ لا commit/push/PR/merge/نشر/تغيير فرع؛
لا نداءات إنتاج/أسرار/اعتمادات.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R6-INDEPENDENT-ADVERSARIAL-REVIEW

## Goal
مراجعة **مستقلة عدائية** (مصدرية) لمقترح رفع المرفقات الآمن **r6** (`docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md`)،
وفق `AGENTS.md`، **قراءة فقط** (لا تنفيذ، لا نداءات إنتاج، لا أسرار، لا commit/push/PR/merge/نشر/تغيير فرع).

## Acceptance criteria
1. إعادة جلب/تجزئة كل مصدر مثبّت يعتمد عليه r6 بشكل مستقل (لا نقل من المقترح).
2. التحقق من ادّعاء r6 المركزي (N-1: مراقبة غير خطأ ≠ قراءة ناجحة؛ لا بدائية تُثبت F6b).
3. تقييم كل ملاحظات r5 (N-1…N-5) وحالة/احتفاظ/ثوابت r6.
4. إيجاد ملاحظات جديدة (إن وُجدت) مع دليل مصدري + حكم.
5. كتابة ملف المراجعة تحت `docs/reviews/` + تحديث PROGRESS/الذاكرة + تقرير عربي.

## Done
- قُرئ `AGENTS.md` (165 سطرًا) والمقترح كاملًا (2098 سطرًا) والمراجعة الذاتية r6 (121 سطرًا) ومراجعة r5 (440 سطرًا).
- أُعيد جلب/تجزئة المصادر المثبّتة (SDK `9f7d5cb1…`، sandbox-server `43e91604…`، enterprise `3fac53df…`، OpenHands `a8aaf681…`) في `/tmp/r6rev`.
- تحقّق مصدري كامل لادّعاء N-1: `terminal_session.py` (`72504a4d…`) يُرجع `TerminalObservation` بـ `exit_code` **بلا** `is_error`
  على مسار الأمر المكتمل (أسطر 282-287)؛ `is_error=True` فقط في 506/520/526/542/608/670؛ `Observation.is_error=False` افتراضًا
  (`schema.py` `76b4f42a…`, سطر 417). كذلك `file_editor` (`view` يتطلّب مسارًا **مطلقًا**، سطر 666؛ ملف مفقود ⇒ `ToolError`؛ قصّ 16000)
  و`read_file` المُهيكل (gemini preset، ليس افتراضيًا) — كلها **تطابق** نص r6.
- **R6-1 (MEDIUM، جديد، مصدري — مسبّب الحكم):** نسخة **الملف المُجسّد** (delivered copy) تُحذف عند `expires_at` حين لا تصل العملية إلى
  `delivered` (§5.10 سطر 948؛ §5.9 سطر 845). وبما أن r6 يجعل `delivered` **غير قابل للوصول** اليوم (لا U-3)، فكل ملف يُجسّد
  فعليًا **يُحذف ≤ 15 دقيقة** — وهو صنف الحذف المبكر T-18/T-19 الذي يقول المستند إنه أغلقه. يتناقض مع §5.14.2 خطوة 7 («يبقى ملف الوكيل
  لمدى المحادثة»).
- **R6-2 (MEDIUM، جديد):** نموذج ثقة U-3 غير محدَّد — يُسمح بأن يُصدِره «القارئ»؛ لم يُنصّ على أن المُصدِر **موثوق وغير تابع للوكيل**،
  ولا كيفية مصادقته ⇒ احتمال إعادة فتح ثغرة F6a بمستوى أعلى (تأكيد قراءة كاذب).
- **R6-3 (LOW، جديد، مصدري):** «سجل الأحداث القابل للوصول من السحابة» هو **نسخة مُستنسخة بالاستطلاع** (`remote_sandbox_service.py`
  `d239ec43…`: `poll_agent_servers`→`refresh_conversation`→`save_event`، أسطر 1256/1345/1438) وقراءتها **غير ذرّية** ⇒ قراءة ممزّقة محتملة؛
  شرط «لا حدث خطأ لاحق» يحتاج مصدرًا **هادئًا**/إعادة تحقّق من agent-server.
- **R6-4 (LOW، جديد):** القارئ المسمّى (`file_editor view`) يتطلّب مسارًا **مطلقًا**، لكن `delivered_path` **نسبي** ⇒ «مسار قابل للقراءة» غير مُثبت من طرف إلى طرف.
- **R6-5 (INFO، جديد):** نص «seven lifecycle facts» قديم باقٍ في §1 (سطر 106) وفي صف r5 بـ §13 ⇒ تناقض مع نموذج «ثماني الحقائق».
- **الحكم:** `NEEDS_REVISION` (لا `BLOCKED`). الملاحظات كلها **توثيقية/عقدية**؛ لا آلة upstream جديدة مطلوبة.

## Verification
- `sha256` (هذه الجلسة): المقترح r6 `a02b9747…` (2098 سطرًا)؛ المراجعة الذاتية r6 `908caa60…`؛ مراجعة r5 `4d5d7088…`.
- ملف المراجعة الجديد: `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R6-INDEPENDENT-ADVERSARIAL-REVIEW.md`.
- لا اختبارات (مراجعة فقط)؛ لا كود/مخطط/سلوك تغيّر.

## Not implemented / out of scope
- **P0 غير منفّذ.** U-3/U-2 مقترحات غير منفّذة upstream. لم يُشغَّل أي اختبار للميزة (غير موجودة).
- **UNVERIFIED:** مواصفة Cloud V1 الحيّة لم تُعد جلبها (الاعتماد على 1.87.1 المنصوص + راوتر `enterprise` المثبّت)؛ قيمة `sleep_interval` لـ `poll_agent_servers` لم تُقرأ (وجود مسار الاستطلاع تحقّق مصدريًا، القيمة لا).

## Assumptions / decisions
- عُرّف «مانع» كالسابق: ما يمنح `delivered` بلا دليل كافٍ، أو يُهلك محتوى يحتاجه الوكيل، أو يمنع موافقة المالك.
- المراجعة مستقلة (سياق جديد، مؤلف مختلف عن المقترح/المراجعات الذاتية/مراجعات r2–r5).

## Verdict
**DONE (مراجعة مستقلة)** — الحكم `NEEDS_REVISION`؛ الادّعاء المركزي لـ r6 (N-1) **تحقّق صحيح**، وكل ملاحظات r5 مُعالَجة،
لكن ظهرت ملاحظتان مانعتان (R6-1/R6-2) + ثلاث ملاحظات أقل (R6-3/R6-4/R6-5).

## Safety
قراءة فقط: لم يُعدّل المقترح ولا أي ملف متعقّب آخر؛ أُضيف ملف مراجعة واحد + تحديث PROGRESS/الذاكرة؛ الشجرة غير المتعلقة محفوظة؛
لا commit/push/PR/merge/نشر/تغيير فرع؛ لا نداءات إنتاج/أسرار/اعتمادات.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R7-INDEPENDENT-ADVERSARIAL-REVIEW (2026-11-11)

## Goal
مراجعة عدائية **مستقلة** (سياق جديد) لمقترح r7 الحالي لميزة رفع/تسليم المرفقات الآمنة، مدعومة بالمصادر
المثبّتة. **قراءة فقط**: بلا نداءات إنتاج/أسرار/كتابة على المقترح، وبلا commit/push/PR/merge/نشر.

## Acceptance criteria
1. مراجعة r7 بمصادر مثبّتة (إعادة جلب/تجزئة مستقلة) — لا اعتماد على نسخ سابقة.
2. التحقق/الدحض لكل من R6-1…R6-5.
3. فحص الاتساق الداخلي (لا تعارض مع §5.10؛ لا نص «seven lifecycle facts» حيّ).
4. مراجعة عدائية فعّالة: محاولة إسقاط r7 وإيجاد ملاحظات جديدة (source-grounded).
5. ملف مراجعة واحد فقط هو الأثر المُنشأ.

## Done
- قُرئ المقترح r7 (2504 سطرًا، `d4e4fdc8…`) والمراجعة الذاتية r7 ومراجعة r6 كاملة.
- أُعيد جلب/تجزئة المصادر المثبّتة (SDK `9f7d5cb1…`، sandbox-server `43e91604…`، enterprise `3fac53df…`) في `/tmp/r7ir`.
- **تحقّق صحيح** لأربعة ادّعاءات مركزية في r7: (R6-1) نسخة C2 لا تُستردّ عند `expires_at`؛ (R6-2) U-3 يحتاج
  مُصدِرًا موثوقًا غير تابع للوكيل؛ (R6-3) مخزن أحداث Cloud نسخة مستطلعة (`poll_agent_servers` سطر 1256→
  `refresh_conversation` 1345→`save_event` 1438، `d239ec43…`)؛ (R6-4) قارئ file_editor يتطلّب مسارًا **مطلقًا**
  (`validate_path` سطر 666، `a1d735d4…`). لا إضعاف لأي صف تهديد/ثابت P0/معيار قبول (T-18/T-19/I10/I12/I13/I14/7b/7c مُقوّاة).
- **R7-1 (MEDIUM، جديد، مصدري):** مسار استرداد C2 الوحيد غير-F7 («إزالة مساحة العمل») **غير مُثبَت** بالكود المثبّت:
  حذف المحادثة في Cloud **يؤرشف** مساحة العمل (`_finalize_sandbox_delete` سطر 1050 → `archive_conversation_workspace`
  → `workspace_archive.archive_workspace` سطر 334) ثم يحذف **الـ sandbox فقط** إن لم يبقَ محادثة مرجعية (سطر ~1090)؛
  وagent-server يحذف دليل المحادثة **مع الإبقاء على مساحة العمل** (`conversation_service.py` سطر 1911، `9e9b3e63…`).
  وبالتجميع (`SandboxGroupingStrategy` غير `NO_GROUPING`، `settings_models.py` سطر 767) يُبقي شقيق المحادثة الـ sandbox
  حيًّا ⇒ لا تُزال مساحة العمل. المسار الحقيقي الوحيد = «idle reap» لـ sandbox (غير مُنمذَج في r7، وغير محدود زمنيًا).
  ⇒ ادّعاء «المحادثة المنتهية ⇒ C2 يزول» **غير صحيح**، وحدّ Q18 مُقلَّل.
- **R7-2 (MEDIUM، جديد، مصدري):** عقد المسار يحلّ جذر مساحة العمل من مصدر **لا يحمله**: `_get_agent_server_context`
  يعرض `sandbox_spec.working_dir` (القاعدة غير المُجمَّعة) فقط (`app_conversation_router.py` سطر 278)، بينما
  `bind_local_conversation_runtime` يأخذ الجذر من agent-server (`runtime_router.py` سطر 41) = المسار **المُجمَّع**
  `{base}/{conversation_id.hex}`. المسار المثبَّت موجود فقط في وسم `archiveworkspacepath` (سطر 65) الذي لا يقرأه الـ helper.
- **R7-3 (LOW، جديد):** وصف «poll loop» ليس شاملًا: الاستطلاع **مشروط** بعدم وجود URL عام (`remote_sandbox_service.py`
  سطر 1518-1526)؛ وإلا فالـ webhook هو المُغذّي. **R7-4 (INFO):** تصنيفان «ثمانيّان» متوازيان (L1–L8 وF1–F7/F6a/F6b) بلا خريطة تقاطع.
- **الحكم:** `NEEDS_REVISION` (لا `BLOCKED`).

## Verification
- `sha256` (هذه الجلسة): المقترح r7 `d4e4fdc8…` (2504 سطرًا)؛ المراجعة الذاتية r7 `a72f12a0…`؛ مراجعة r6 `e264ebdf…`.
- ملف المراجعة المُنشأ: `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R7-INDEPENDENT-ADVERSARIAL-REVIEW.md`.
- `git status`: لم يُعدَّل أي ملف متعقّب بواسطتي؛ الشجرة غير المتعلقة محفوظة. لا اختبارات (مراجعة فقط).

## Not implemented / out of scope
- **P0 غير منفّذ.** U-3/U-10/U-11 مقترحات غير منفّذة upstream. لم يُشغَّل أي اختبار للميزة (غير موجودة).
- **UNVERIFIED:** مواصفة Cloud V1 الحيّة لم تُعد جلبها؛ قيمة `sleep_interval` ومسار الـ webhook لم تُقرأ؛ **توقيت**
  الـ idle reap خارج المستودعات الثلاثة المثبّتة.

## Assumptions / decisions
- «مانع» = ما يُدخل اعتمادًا غير مُثبَت في عقد الأمن، أو يمنع موافقة المالك. عُرّف R7-1/R7-2 كمانعين لأنهما يُبطلان
  ادّعاءات عقدية جديدة يعتمد عليها المقترح.
- المراجعة مستقلة: مؤلف مختلف عن المقترح/المراجعة الذاتية/مراجعات r2–r6.

## Verdict
**DONE (مراجعة مستقلة)** — `NEEDS_REVISION`؛ إصلاحات r6 الخمسة **مُتحقَّقة**، لكن ظهرت ملاحظتان مانعتان جديدتان
(R7-1/R7-2) + ملاحظتان أقل (R7-3/R7-4).

## Safety
قراءة فقط: لم يُعدَّل المقترح ولا أي ملف متعقّب آخر؛ أُضيف ملف مراجعة واحد + تحديث PROGRESS/الذاكرة؛
لا commit/push/PR/merge/نشر/تغيير فرع؛ لا نداءات إنتاج/أسرار/اعتمادات.

---

# PROGRESS — OHB2-P0-SECURE-UPLOAD-PROPOSAL-R8-R7-INDEPENDENT-FINDINGS-REMEDIATION (2026-11-11)

## Goal
معالجة ملاحظات المراجعة العدائية **المستقلة** لـ r7 وإنتاج **المقترح r8**. توثيق فقط.

## Acceptance criteria
1. معالجة R7-1…R7-4 داخل المقترح r8، دون إضعاف أي متطلّب أمني/صف تهديد/ثابت P0.
2. إسناد كل ادّعاء جديد إلى المصادر المثبّتة (إعادة جلب/تجزئة هذه الجلسة).
3. اتساق داخلي كامل (لا بقايا لنصّ «إزالة مساحة العمل» أو لادّعاء جذر مساحة العمل من الـ helper).
4. أثر واحد جديد: مراجعة ذاتية r8. لا commit/push/PR/merge/نشر.

## Done
- قُرئت مراجعة r7 المستقلة (423 سطرًا، `1b276ac6…`) كاملة، وأقسام r7 المستهدفة (§5.9، §5.10.0–§5.10.5، §5.14.0/§5.14.2/§5.14.4، §5.15.4/§5.15.5، §6، §8.1، §9، §10.1، §11، §12، §13).
- أُعيد جلب/تجزئة المصادر المثبّتة في `/tmp/r8ir` وتطابقت البصمات مع مراجعة r7.
- **R7-1:** أُلغي افتراض «حذف المحادثة يزيل مساحة العمل»؛ صار r8 يصرّح أن حذف/أرشفة المحادثة **يؤرشف ويُبقي** مساحة العمل
  (`_finalize_sandbox_delete` 1050 → `archive_conversation_workspace` 1071 → `archive_workspace` 334)، وأن الـ sandbox
  يُهدم فقط عند عدم وجود محادثة شقيقة (1083-1091)، وأن حذف agent-server **يُبقي** مساحة العمل (`conversation_service.py` 1911).
  المسار الوحيد المرئي للإزالة الفيزيائية = «runtime-api idle reap» (غير مُنمذَج، مؤجّل بلا حدّ عند التجميع). **اليوم لا يوجد
  حدث محادثة واحد يستردّ C2.** قُوّي حدّ Q18 ولم يُخترع أي بدائي تنظيف. (§5.10.1، §5.10.3، §5.10.4، §5.9، §5.14.2 step 7،
  §5.14.4، T-19/T-24، I12، §9 7b، §10.1، Q18، §11، §13.)
- **R7-2:** ثُبِّت المصدر المرجعي لجذر مساحة العمل (وسم `archiveworkspacepath` أو استعلام agent-server لـ `workspace.working_dir`)،
  وبيّن r8 أن `_get_agent_server_context` يحمل القاعدة غير المُجمَّعة فقط، وأُضيف عقد **provenance/binding** (ربط بـ
  `(principal, conversation_id, operation_id)`)، وصُنِّف **U-12 جديد + UNVERIFIED** مع **fail-closed**.
  (new §5.15.6، §5.14.2 step 3، §5.15.5، §5.15 U-12، §7.0، §7.1، §7.4، T-25، I15، Q22.)
- **R7-3:** فُصلت الحالة **المرجعية** (سجل agent-server) عن **النسخة** (مخزن Cloud)، وذُكر المسارَان (استطلاع **فقط** عند غياب URL عام، وإلا webhook)، وبقي شرط quiescence على المسارَين. (§5.15.4، U-10، §11، Q20، §10.1.)
- **R7-4:** أُضيفت خريطة تقاطع كاملة **L1–L8 ↔ F1–F7/F6a/F6b** (new §5.10.0.1) + إحالة من §5.14.0.
- كُتبت المراجعة الذاتية: `docs/reviews/OHB2-P0-SECURE-UPLOAD-PROPOSAL-R8-SELF-REVIEW.md`.

## Verification
- `sha256` r8 (هذه الجلسة): `229b5ae18e0222454f10bef4b94562736b983f711c07a452a35b5226fb240645` (2770 سطرًا، من 2504 في r7).
- `sha256` مدخلات: المقترح r7 `d4e4fdc8…`، مراجعة r7 المستقلة `1b276ac6…` (423 سطرًا).
- `grep`: لا بقايا لـ «workspace is removed/removal» كمسار استرداد C2؛ ولا ادّعاء أن الـ helper يحلّ الجذر لكل محادثة.
- `git status`: لم يُعدَّل أي ملف متعقّد بواسطتي؛ الشجرة غير المتعلقة محفوظة. لا اختبارات (توثيق فقط).

## Not implemented / out of scope
- **P0 غير منفّذ.** U-3/U-10/U-11/U-12 مقترحات غير منفّذة upstream. لا اختبار للميزة (غير موجودة).
- **UNVERIFIED:** التوقيت/التأخير الدقيق لـ idle reap (خارج المستودعات المثبّتة)؛ قيمة `sleep_interval`؛ تأخّر مسار webhook؛ مواصفة Cloud V1 الحيّة.

## Assumptions / decisions
- «مانع» = ادّعاء عقدي جديد غير مُسند بالمصدر. عُولج R7-1/R7-2 كمانعَين. لم يُخفَّف أي متطلّب أمني.
- لم يُخترع أي بدائي تنظيف لـ C2؛ بقي الحدّ غير المحدود مُعلَنًا ومُقوّى.

## Verdict
**DONE (توثيق)** — r8 يعالج R7-1…R7-4، والمراجعة الذاتية r8 مكتوبة. مطلوب مراجعة عدائية **مستقلة** لـ r8 قبل الاعتماد.

## Safety
توثيق فقط: عُدّل المقترح (ملف غير متعقّب) وأُضيف ملف مراجعة ذاتية + تحديث PROGRESS/الذاكرة؛ لا commit/push/PR/merge/نشر؛
لا نداءات إنتاج/أسرار/اعتمادات.

---

# OHB2-P0-A2 — دورة حياة دفعة المرفقات المحلية + التفويض

## الهدف
تنفيذ **P0 Stage A2 فقط** حسب `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md` (R4)
و`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md`: ربط كل ملف مدعوم بـ (مستخدم + محادثة + دفعة)،
تثبيت `T0` عند أول ملف، مهلة 15 دقيقة **بلا تمديد**، ورفض المحادثة المشاهدة (tombstone) — كل ذلك **محليًا**
بلا أي إرسال بعيد. خارج النطاق: A3 (نص مصاحب/نية إرسال)، A4 (تنظيف/كنس)، B (تسليم بعيد).

## معايير القبول
1. مرفق مدعوم (`Document`) ⇒ قبول آمن + صف عنصر `pending` **قبل** أي بايت (row-first) ⇒ `stored` بعد تحقّق.
2. `T0` يُثبَّت مرة واحدة عند أول ملف ولا يُمدَّد أبدًا (لا UPDATE يلمس `t0`).
3. دفعة `pending` منتهية (T0+15د) ⇒ **ترفض** الملف الجديد و**تبدأ دفعة جديدة** (R4-literal).
4. محادثة مشهدة (deleted) ⇒ رفض (fail closed) **بلا** أي نداء `get_conversations` بعيد.
5. عزل بين المستخدمين: معرّف الدفعة وحده ليس تفويضًا.
6. `Document` ⇒ `handle_attachment`، باقي الوسائط ⇒ مسار الرفض القديم، والفلتران **متمايزان تمامًا**.
7. مفيش A2 scope creep: لا outbox/إنشاء شات/تسليم بعيد/كنس.

## الملفات
- `bot/attachments.py` (جديد/موسّع): قسم A2 — `classify_incoming_file`، `BatchDecision`، `BatchAcceptance`،
  `batch_deadline`/`batch_is_expired`، `normalize_declared_size`، `precheck_rejection`، `AcceptOutcome`،
  `AttachmentService.accept`. أُعيد استخدام `StagingStore` (A1) و`bot.files` (`authorize_conversation_detailed`).
- `bot/db.py`: دورة حياة الدفعة — `latest_pending_attachment_batch`، `mark_attachment_batch_status`،
  `accept_attachment_item[_into_new_batch]` (كتابة ذرّية للصف + نتيجة التحديث)، وتوسيع `set_attachment_item_status`
  بحقل `staging_token` (استعلامات ثابتة).
- `bot/handlers.py`: `handle_attachment` + نصوص الرسائل.
- `bot/app.py`: فصل فلتر المرفقات (`SUPPORTED_ATTACHMENT_FILTER` = Document؛ `UNSUPPORTED_ATTACHMENT_FILTER` = الباقي `& ~Document`).
- `tests/test_attachment_batch_lifecycle_a2.py` (جديد)، `tests/test_unsupported_attachment_rejection.py` (تحديث).

## Done
- المرحلة A2 كاملة + تصحيح عيبين متوسطين من المراجعة المستقلة:
  - **F-1:** الصف الدائم **ما كانش** بيسجّل `staging_token` ⇒ الملف المؤقّت ما ينفعش يتكنس في A4. أُصلح: التوكن
    يُولَّد قبل الصف الدائم ويُخزَّن في الصف (المسارَين + `set_attachment_item_status`)، و`store(staging_token=...)` يعيد استخدامه.
  - **F-2:** `display_name` كان بيتخزّن **خامًا**. أُصلح: يُخزَّن `sanitize_display_name(display_name)` (بيانات وصفية فقط).
  - **F-8:** الفلتران كانا **متداخلين** لرسالة تحمل مستندًا + أنيميشن/فيديو/صوت/صورة. أُصلح بجعل غير المدعوم `& ~Document`
    (كان السلوك صحيحًا فعليًا بسبب تفرد PTB لكل مجموعة، لكن الادّعاء/الاختبار كانا غير دقيقين).
- المراجعة العدائية المستقلة (جلسة Cloud منفصلة): **PASS_WITH_NOTES**؛ كل ضمانات A2 صمدت و5/5 طفرات مرصودة.
  الأثر: `docs/reviews/OHB2-P0-A2-INDEPENDENT-ADVERSARIAL-REVIEW.md`.

## Verification
- `pytest -q` (كامل): كل الاختبارات تمرّ، `EXIT=0` (لا فشل).
- `node --test tests/frontend/*.test.js`: 219 pass / 0 fail.
- `pyflakes bot/ automation/ tools/ main.py tests/`: نظيف.
- `bandit -lll -s B613` على الملفات المتغيرة: High=0، Medium عاد إلى الأساس (14) بعد إعادة صياغة الاستعلام.
- اختبارات الطفرات: تعطيل حفظ التوكن ⇒ فشل اختبارَي F-1؛ عدم تعقيم الاسم ⇒ فشل اختبار F-2.
- بصمات الملفات المحمية لم تتغيّر: REGISTER `846a9b23…`، PLAN `06be7ea8…` (والـ PROPOSAL/SECURE-API كذلك).

## Not implemented / out of scope
- A4 (كنس العناصر المعلّقة/المنتهية) — لاحقًا. C1/C2/C3 — مسجّلة في الـ register.
- F-3/F-4/F-5/F-6/F-7 (LOW/INFO من المراجعة): مقبولة/مؤجّلة (موثّقة في أثر المراجعة).

## Assumptions / decisions
- **R4-literal:** الدفعة المنتهية ترفض الملف **وتبدأ دفعة جديدة** (القديمة تُوسَم `expired`، `t0` بلا لمس).
- التفويض عبر `authorize_conversation_detailed` وحده (fail closed)، والتفويض **قبل** أي كتابة دائمة/تنزيل.
- لا commit/push/PR/merge/نشر (بانتظار إذن المالك).

## Branch / commits
- الفرع الحالي (workspace) — لا commit ولا push حتى الآن.

## Suggested next step
اعتماد A2 (أو طلب تعديلات)، ثم بدء A3 (النص المصاحب/نية الإرسال) في خطوة منفصلة.

---

## OHB2-P0-A2-F4-DUPLICATE-RESULT-REMEDIATION-AND-F5-OWNER-DECISION-BRIEF (2026-11-11)

### Goal / acceptance criteria
- **Task A (F-4):** مسار التكرار **ما يرجّعش** معرّف عنصر مُفبرَك؛ تمييز دقيق بين (جديد حقيقي/تكرار
  بمعرّف حقيقي/تكرار بلا معرّف/مرفوض/فاشل). حفظ دلالات الديدَب/الإقرار، بلا نظام ديدَب ثانٍ.
- **Task B (F-5/F-6):** تحليل الفرق 10/15 دقيقة + موجز قرار مالك. **بلا تغيير سلوك** إلا لو قرار مالك
  صريح + متطلّب R4 يُصرّحان بذلك (لا يوجد ⇒ لا تغيير).
- **خارج النطاق:** A3/A4/Group B/Group C/إصدار/قبول/نشر.

### Done
- **F-4 (DONE):** `accept_attachment_item` + `accept_attachment_item_into_new_batch` ترجّع `None` عند
  التكرار (مع تسجيل `duplicate_completed` ذرّيًّا)؛ `AcceptOutcome.DUPLICATE` جديد؛ `accept()` ترجّعه
  **قبل** أي تنزيل/تخزين؛ الـ handler يردّ نص القبول نفسه بلا لمس النتيجة الدائمة.
- **Task B (DONE):** موجز قرار: `docs/decisions/OHB2-P0-F5-F6-ROUTE-ATTACHMENT-WINDOW-OWNER-DECISION-BRIEF.md`
  (موصى به: حسم F-5/F-6 في A3؛ بلا تغيير الآن).

### Verification
- `pytest -q tests/test_attachment_batch_lifecycle_a2.py`: **48 passed** (كان 44).
- الحزم المتعلّقة (A2+A1+schema+rejection): **116 passed**.
- `pytest -q` (كامل): **2692 passed** (كان 2688)، `EXIT=0`.
- `node --test tests/frontend/*.test.js`: 219 pass / 0 fail.
- `pyflakes bot/ automation/ tools/ main.py tests/`: نظيف (exit 0).
- `bandit -r bot/ automation/ main.py -lll -s B613`: **High=0**.
- طفرات F-4 (نسخة معزولة): إرجاع `batch_id` (APPEND) / `batch_id` (NEW) / إزالة حارس الخدمة /
  إزالة فرع الـ handler ⇒ **كلها مرصودة**.
- بصمات الملفات المحمية لم تتغيّر: REGISTER `846a9b23…`، PLAN `06be7ea8…`، PROPOSAL `6ea52deb…`.

### Assumptions / decisions
- `DUPLICATE` **ليس** في مجموعة `mark_explicitly_ignored` ⇒ لا يُكتب فوق `duplicate_completed`.
- ردّ التكرار = نص القبول (idempotent، صادق) — مفيش ادّعاء عنصر جديد.
- **لا** تغيير لنافذة route (F-5) ولا للنافذتين (F-6) — بانتظار قرار المالك.

### Not implemented / out of scope
- F-5/F-6 سلوكيًّا (قرار مالك مطلوب). A3/A4/B/C. لا commit/push/PR/merge/نشر.

### Branch / commits
- الفرع الحالي (workspace) — لا commit ولا push.

### Suggested next step
قرار المالك على سؤال F-5/F-6 (§8 في الموجز)، ثم بدء A3.

---

## OHB2-P0-A2-FAIL-CLOSED-WRITER-REGRESSION-TESTS (2026-11-11)

### Goal / acceptance criteria
- إغلاق فائدتَي التغطية LOW-1/LOW-2 من مراجعة F-4: طفرة M6 (ابتلاع استثناء الكاتب ⇒ None)
  وطفرة M9 (إزالة rollback) لازم يكشفهما اختبار انحدار.
- **اختبارات فقط**؛ صفر تغيير في سلوك الإنتاج. بلا commit/push/PR/merge/نشر. A3/A4 غير مُصرَّح بهما.

### Done
- اختباران جديدان في `tests/test_attachment_batch_lifecycle_a2.py`:
  - `test_writer_exception_inside_transaction_is_not_a_duplicate` (M6).
  - `test_writer_rollback_leaves_no_partial_state_on_append` (M9).
- الحقن **داخل معاملة الكاتب الحقيقية** عبر `_mark_processed_nocommit` (يُنادى بعد إدراج صف
  العنصر وقبل `commit`) ⇒ مسار حقيقي، مش غلاف مزيّف. يغطّي: انتشار الاستثناء الأصلي، لا تحويل
  إلى None/DUPLICATE/ACCEPTED، لا علامة `duplicate_completed`، لا صفوف جزئية، وإعادة محاولة صحيحة.

### Verification
- اختبارا الانحدار: **2 passed** على الشجرة السليمة.
- A2 كامل: **50 passed** (كان 48). A2+A1+schema+rejection: **118 passed**.
- الكامل: **2694 passed** (كان 2692)، `EXIT=0`.
- `pyflakes`: نظيف. `bandit -lll`: High=0. `node --test`: 219 pass.
- الطفرات (نسخة معزولة `/tmp/rev5`، الشجرة الحقيقية لم تُمَس):
  - **M6** (ابتلاع ⇒ None، في الكاتبَين): الاختباران **فشلا** (DID NOT RAISE).
  - **M9** (إزالة rollback، في كاتبي A2 فقط): الاختباران **فشلا** (صفوف جزئية + DID NOT RAISE).
- الملف الوحيد المتغيّر: `tests/test_attachment_batch_lifecycle_a2.py`. مجموعة ملفات
  `git status` مطابقة تمامًا لخط الأساس (`0b31e66f…`)؛ diffstat الإنتاجي مطابق (app 29/db 418/handlers 256).
- بصمات الملفات المحمية لم تتغيّر: REGISTER `846a9b23…`، R4 `06be7ea8…`، P0 `6ea52deb…`.

### Assumptions / decisions
- اختيار `_mark_processed_nocommit` كنقطة حقن لأنها **آخر خطوة قبل `commit`** بعد إدراج العنصر ⇒
  تحدث بعد تعديل دلالي حقيقي (يفيد M9) وفي نفس المعاملة (يفيد M6).
- بلا تعديل سلوك/`db.py`/`handlers.py`/`attachments.py`.

### Not implemented / out of scope
- A3/A4/B/C. لا commit/push/PR/merge/نشر.

### Suggested next step
قرار المالك على F-5/F-6، ثم A3.

---

## OHB2-P0-A3-LOCAL-ACCOMPANYING-TEXT-INTENT (2026-11-13)

### Goal / acceptance criteria (من رسالة المهمة)
- تنفيذ A3: ربط نصّ مصاحب مؤهّل بدفعة واحدة بالضبط + نيّة محلية متينة (لا إرسال بعيد).
- AC: (1) مخطّط/حالة معتمدة؛ (2) ذرّية النيّة+النتيجة؛ (3) دفعة واحدة فريدة؛ (4) فشل مغلق عند
  الغموض عبر المحادثات/الدفعات؛ (5) الدفعة المنتهية لا تُحيا/لا تتحوّل لبرومت؛ (6) فصل 10/15؛
  (7) D-28 حرفيًّا؛ (8) `rejected_ineligible` مع حدّ الإقرار؛ (9) الفشل التقني fail-closed؛
  (10) ردّ الرفض أفضل-جهد بلا exactly-once؛ (11) لا outbox/إرسال بعيد؛ (12) لا دعم captions/مجموعات؛
  (13) A0/A1/A2 سليمة؛ (14) نتائج فعلية للاختبارات/الفحوص؛ (15) لا تغييرات غير مصرّح بها.

### Implementation map (Phase 1)
- ملفات: `bot/db.py` (عمود/حالة/طرق ذرّية)، `bot/attachment_text.py` (D-28، وحدة نقيّة جديدة)،
  `bot/handlers.py` (فرع A3 قبل البرومت العادي)، `bot/update_outcomes.py` (`rejected_ineligible`)،
  اختبارات جديدة + تحديث تعدادات الحالة.
- التصميم الذرّي: `BEGIN IMMEDIATE` + `UPDATE ... WHERE batch_id=? AND status='pending'` (CAS) +
  `_mark_processed_nocommit(...)` في نفس المعاملة ⇒ نصّ+حالة+نتيجة إما معًا أو لا.
- أسبقية المعالج: فرع A3 **قبل** فحص انتهاء route وقبل أي `_send_prompt`.
- استعلام عبر المحادثات: `list_live_pending_attachment_batches(telegram_id)`.
- تكامل الإقرار: `rejected_ineligible` مضاف إلى `_ACK_ELIGIBLE` (مصدر واحد).
- ملاحظة نطاق: A3 **محلي فقط** — تحقّق محلي (route/ملكية تيليجرام/ربط المحادثة/الحالة/المهلة/شاهد
  الحذف). **بلا** نداء بعيد (D-26 يعرّف الملكية كملكية مستخدم تيليجرام محليًّا).
- اختبارات: `tests/test_attachment_text_a3.py` (تحقّق D-28)، `tests/test_attachment_intent_a3.py`
  (ذرّية/توجيه/إقرار)، وتحديث `tests/test_attachment_batch_schema.py`.

### Done (A3 — محلي فقط)
- `bot/update_outcomes.py`: نتيجة جديدة `REJECTED_INELIGIBLE` + إضافتها لـ `_ACK_ELIGIBLE` (مصدر
  الإقرار الواحد) ⇒ مؤهّلة للإقرار؛ `failed_*`/`partial_or_unknown` تبقى غير مؤهّلة.
- `bot/db.py`:
  - حالة دفعة جديدة `intent_recorded` (بين `pending` و`dispatching`) + تحديث التعداد/التعليق.
  - عمود `intent_text` في `attachment_batches` (مخطّط جديد + ترحيل إضافي غير مدمّر لقواعد ما قبل A3).
  - `AttachmentBatch.intent_text` + تحديث `_row_to_attachment_batch`.
  - `list_live_pending_attachment_batches(telegram_id, now_iso)` (عبر المحادثات، حيّة فقط).
  - `has_expired_pending_attachment_batch(telegram_id, now_iso)`.
  - `record_attachment_intent(...)`: `BEGIN IMMEDIATE` + CAS (`status=pending`) + إعادة تحقّق
    ملكية/محادثة/مهلة **داخل المعاملة** + كتابة النتيجة ذرّيًّا (`durable_intent_recorded`؛
    `duplicate_completed` للتحديث المكرّر).
  - `record_rejected_ineligible(...)`: نتيجة نهائية متينة في معاملة واحدة (بلا `update_id` ⇒ False).
  - `_attachment_batch_deadline` مساعد محلي (تفادي دورية الاستيراد مع `attachments`).
- `bot/attachment_text.py` (جديد، نقيّ): تنفيذ **D-28** حرفيًّا (توحيد CRLF/CR⇒LF، رفض NUL/C0/C1
  عدا TAB/LF، ≥1 غير مسافة، حدّ 4096 code point بعد التوحيد، بلا قصّ/بلا NFC/بلا حذف صامت).
- `bot/handlers.py`: فرع A3 `_handle_accompanying_text` في `handle_text` **قبل** أي مسار برومت
  (وقبل فحص انتهاء route)؛ `_reject_accompanying_text` (نتيجة نهائية commit ثم ردّ أفضل-جهد).
  أسبقية fail-closed: multi-batch / route mismatch / no route / deleted / expired ⇒ رفض نهائي.
  لا `outbox` ولا نداء بعيد في مسار A3.

### Verification (A3)
- `tests/test_attachment_text_a3.py` (18) + `tests/test_attachment_intent_a3.py` (26) + تحديث
  `tests/test_attachment_batch_schema.py` (17، منها ترحيل ما قبل A3).
- الكامل: **2739 passed** (خط الأساس 2694)، `EXIT=0`.
- `pyflakes` نظيف؛ `bandit -lll` High=0؛ `node --test` 219 pass / 0 fail.
- طفرات في نسخة معزولة (الشجرة الحقيقية لم تُمَس، وتمّت الاستعادة والتحقّق):
  - M1 حاجز الغموض (`len(live)>1`) ⇒ فشل اختبا الغموض. M2 مهلة `record_attachment_intent` ⇒
    فشل اختبار الانتهاء. M3 حذف كتابة النتيجة الذرّية ⇒ فشل اختبار الذرّية.
  - M4 إزالة `rejected_ineligible` من `_ACK_ELIGIBLE` ⇒ 5 إخفاقات. M5 إبطال فحص محارف التحكّم ⇒
    5 إخفاقات. M6 ربط route ⇒ فشل اختبارَي «محادثة أخرى/بلا route».

### Assumptions / decisions
- **A3 محلي فقط** (D-09-R2): التحقّق محلي (ملكية تيليجرام = المالك نفسه + route + ربط + مهلة +
  شاهد حذف). **بلا** نداء ملكية بعيد — مطابق D-26 (الملكية = ملكية المستخدم/الحالة/الدفعة محليًّا).
- نصّ مرفوض **نهائيًّا** فقط ⇒ `rejected_ineligible`؛ أي عطل تقني/سباق غير مفسَّر ⇒ `record_update_failure`
  (غير مؤهّل) — التزام D-30/D-09-R2 fail-closed.
- المهلة تُقيَّم **مرة واحدة ذرّيًّا** داخل معاملة النيّة (D-25 بند 3): حيّ = `now < T0+15د`
  (مطابق `batch_is_expired`)، والمساواة = منتهٍ (fail-closed). الدفعة المنتهية تُرفض بلا وسم (الوسم A4).
- ردّ الرفض **أفضل-جهد بعد الالتزام** (بلا exactly-once، بلا تحويل الرفض النهائي لفشل قابل للإعادة).
- لا دعم captions/مجموعات (D-31): `handle_text` بيفحص `message.text`؛ التعليقات خارج النطاق.

### Not implemented / out of scope
- الإرسال البعيد/التسليم/outbox (B1–B3)، التنظيف/الوسم التلقائي (A4)، الإصدار/القبول (D-19).
- لا commit/push/PR/merge/نشر.

### Independent adversarial review (D-19) — ROUND 1 (Cloud API, 2026-11-11)
- مراجعة عدائية مستقلة عبر Cloud API (المحادثة `dd43624e59624165b87964ca90746a5a`)؛ أعادت بناء
  الأكواد في نسخة منفصلة وشغّلت اختباراتها. الحكم الأول: **NEEDS_REVISION**.
- **F-1 (MEDIUM، حاجب) — مُثبَت ومُصلَح:** دفعة `pending` بـ`t0` غير صالح كانت **لا حيّة ولا منتهية**
  ⇒ النصّ **يسقط لمسار البرومت العادي** (`outbox`/إرسال بعيد) — خرق صريح لـ D-29 بنود 4/5/7.
  الإصلاح: `has_expired_pending_attachment_batch` صارت **fail-closed** (`t0`/`now` غير صالح ⇒ «مش حيّة»)،
  مع حاجز «مفيش صفوف ⇒ False» كي لا يُرفض مستخدم بلا دفعة. اختبار انحدار جديد.
- **F-3 (MEDIUM) — مُصلَح:** الذرّية/الـCAS لم تكن مقفولة باختبار. اختبار حقن عطل جديد
  (`test_intent_write_is_atomic_on_failure`) يثبت التراجع الكامل.
- **F-2/F-4/F-7/F-8 (LOW/خارج النطاق):** F-2 (تغيّرات ack لمسارات العرض) من عمل سابق/خارج A3؛ F-4
  (`attachments.py` غائب عن الـdiff) قيد بيئة المراجعة (الملف موجود فعليًّا ومسجَّل في `app.py`).
  لم تُعدّل (خارج نطاق A3؛ لا كسر لعمل قائم).
- التحقّق: **2741 passed**؛ الاختبارات الجديدة تُسقط طفراتها (F-1 وF-3 مُثبَتان بالطفرة).
- إعادة مراجعة مستقلة (جولة 2، المحادثة `b2cfeacc644e49cba532410e2f1ca7c9`): الحكم **NEEDS_REVISION**.
  - **F1-2 (LOW) — مُصلَح:** `has_expired_pending_attachment_batch` كانت ترجّع `True` عند `now` غير صالح
    حتى بلا أي صفوف ⇒ رفض خاطئ لمستخدم بلا دفعة. أُضيف حاجز `if not rows: return False`.
  - **F1-1a/F1-1b (MEDIUM، سؤال سياسة) — لم يُعدَّل (STOP + توثيق):** دفعة بحالة **غير `pending`**
    (`intent_recorded`/`dispatching`/`uncertain`/`delivered`/`expired`/`rejected`/`failed`) ⇒ النصّ **يسقط
    لمسار البرومت العادي** (لأن `list_live_...`/`has_expired_...` مقيّدتان بـ`status=pending`).
    - هذا **ليس خطأً صريحًا مقابل قرار مالك**: D-29 يحكم «دفعة معلّقة **حيّة**» (= `pending` داخل المهلة)
      و«دفعة **منتهية**»؛ أما الحالات الأخرى فتنتمي لحدّ **A3↔B** (`dispatching`/`uncertain`/`delivered`
      حالات مرحلة B **غير مُصرَّح بها**)، و**A4** (الوسم `expired`).
    - **لماذا لم أُعدّل:** (أ) حجب **كل** الحالات غير `pending` خطأ (الحالات النهائية `delivered`/`expired`/
      `rejected`/`failed` لا غموض فيها، وحجبها **يُعلّق المستخدم دائمًا** ما دامت B غير منفَّذة)؛ (ب) تحديد
      «الحالات النشطة غير المُرسَلة» يتطلّب سياسة مرحلة B (D-10/D-11 غير مُصرَّح بهما) ⇒ **اختراع سياسة**.
      (ج) السلوك الحالي (نصّ بعد تسجيل النيّة = برومت عادي) متّسق مع خطة المراحل («A3 يوجّه النصّ عند وجود
      دفعة **حيّة**»، والحيّ = `pending`)، ويمنع تعليق المستخدم.
    - **المطلوب:** قرار مالك يحدّد أيّ الحالات غير `pending` تحجب البرومت العادي (واقتراح المراجع: حجب
      `intent_recorded`/`dispatching`/`uncertain`/`delivered`). التفاصيل في التقرير النهائي.
- التحقّق بعد الإصلاحات: **2741 passed**؛ `pyflakes=0`؛ `bandit -lll`=0؛ `node --test` 219/0.

### Open policy question (A3↔B boundary) — يتطلّب قرار مالك
أيّ حالات `attachment_batches` غير `pending` يجب أن **تحجب** البرومت العادي (fail-closed) بدل السقوط لمساره؟
الخيارات: (A) الحالي — لا حجب (النصّ برومت عادي)؛ (B) حجب الحالات «النشطة غير المُرسَلة» فقط
(`intent_recorded`، ولاحقًا `dispatching`/`uncertain`) مع ترك النهائية (`delivered`/`expired`/`rejected`/
`failed`) لا تحجب. **لا يُنفَّذ أيّ تغيير بلا قرار مالك** (تجنّب اختراع سياسة).

### Suggested next step
قرار مالك على السؤال أعلاه (F1-1a)، ثم إعادة مراجعة عدائية نظيفة قبل أي إرسال بعيد (B1–B3).

---

## OHB2-P0-A3-TERMINAL-BATCH-ROUTING-COMPLETE-REMEDIATION (2026-11-11)
- **الهدف:** إصلاح F2 (حالة دفعة مجهولة ⇒ fail-open) + F1 (نصّ دفعة نهائية يسقط للبرومت).
- **F2 — DONE (مُصلَح ومُتحقَّق):** في `bot/db.py`: `AttachmentBatchIntegrityError` +
  `has_unknown_attachment_batch_status` (SELECT DISTINCT status بالمِلك، مقارنة بايثون ضد
  `ATTACHMENT_BATCH_STATUSES`)؛ `classify_attachment_routing` تفحص المجهول/NULL **أولًا** وترفع.
  ينتشر لمعالج PTB ⇒ `FAILED_PERMANENT` غير مؤهّل، صفر outbox، صفر نداء بعيد. بلا تغيير SQL schema.
- **F1 — BLOCKED:** لا آلية هوية رسالة↔دفعة مُصرَّح بها ⇒ يحتاج قرار مالك. 7 اختبارات `xfail(strict=True)`.
- **الاختبارات:** `tests/test_attachment_terminal_routing_remediation.py` = 24 pass / 7 xfail.
- **التحقّق:** full suite **2798 passed / 7 xfailed** (خط الأساس 2774)؛ pyflakes=0؛ bandit High=0/Med=17؛
  frontend 219.
- **مراجعة عدائية مستقلة (جلستان):**
  - R1 `fb72c9ca…`: NEEDS_REVISION (F2-1/F2-2/F1-1/F1-2).
  - R2 `bd0e15dc…`: NEEDS_REVISION لكنه **أكّد**: F2-2 مُدحَض، F2-1 متأصّل ومقبول (ليس عيب الإصلاح)،
    لا انحدار A0/A1/A2/A3. المتبقّي BLOCKING-1 (القطعة غير مُلتزَمة — تعارض تعليمة «NO commit») و
    BLOCKING-2 (F1 غير متنازَل عنه). ملاحظتان: البوابة نصّية فقط؛ «الحجب ينفكّ بعد الإصلاح» مُتحقَّق.
- **قرارات (بلا سؤال):** الحالة المجهولة ⇒ استثناء منتشر (كما تنصّ المهمة)؛ F2-1 حجب متأصّل مقبول؛
  البوابة نصّية؛ `xfail(strict=True)` عمدًا؛ لا commit (تعليمة صريحة).
- **الحالة:** PARTIAL. **لا** commit/push/PR. تقرير: `docs/reviews/OHB2-P0-A3-TERMINAL-BATCH-ROUTING-REMEDIATION-REPORT.md`.
- **الخطوة التالية:** قرار مالك على F1 (آلية هوية أو تنازل صريح)، ثم (بإذن) دفع `agent/*` ليتحقّق CI.

---

## OHB2-P0-A0-A1-R4-REVIEW-AND-FINAL-CLOSURE (2026-11-11)
- **الهدف:** إغلاق متطلّبات الأدلّة/المراجعة المتبقّية للـ P0: مراجعة عدائية مستقلة لخطة R4 (§11)،
  إنتاج+مراجعة أدلّة A0 و A1، ثم حسم الإغلاق النهائي.
- **Phase One — مراجعة خطة R4:** **`R4_REVIEW_PASS_WITH_NOTES`**. الحقيقة التاريخية: شرط §11
  (مراجعة مستقلة للخطة **قبل** A0) **لم يتحقّق** قبل A0 (لا ملف مراجعة للخطة موجود — تحقّق شامل)،
  وهذا التقرير مراجعة **بأثر رجعي** تُغلق متطلّب التوثيق ولا تعيد كتابة التاريخ. التقرير:
  `docs/reviews/OHB2-P0-R4-PLAN-INDEPENDENT-REVIEW.md` (`d4a94246…`).
- **Phase Two/Three — A0:** أدلّة `A0_EVIDENCE_SUFFICIENT` + مراجعة `A0_REVIEW_PASS`؛ 3 طفرات
  مُلتقَطة. التقارير: `OHB2-P0-A0-IMPLEMENTATION-EVIDENCE-REPORT.md` (`23979931…`)،
  `OHB2-P0-A0-INDEPENDENT-ADVERSARIAL-REVIEW.md` (`8cfbffa6…`). ملاحظات INFO فقط.
- **Phase Four/Five — A1:** أدلّة `A1_EVIDENCE_SUFFICIENT` + مراجعة `A1_REVIEW_PASS_WITH_NOTES`؛
  5 طفرات مُلتقَطة. انحراف LOW: علَم rollback (F7) غير مُنفَّذ. التقارير:
  `OHB2-P0-A1-IMPLEMENTATION-EVIDENCE-REPORT.md` (`bd026325…`)،
  `OHB2-P0-A1-INDEPENDENT-ADVERSARIAL-REVIEW.md` (`a12faf6f…`).
- **Phase Six — الإغلاق النهائي:** **`P0_CLOSED_WITH_NOTES`**. كل المتطلّبات مستوفاة؛ A2–A4 سارية
  (تجزئات المراجعات مطابقة)؛ A4 remediation PASS؛ لا BLOCKER/HIGH/MEDIUM؛ لا انتهاك قرارات المالك.
  التقرير النهائي: `docs/reviews/OHB2-P0-FINAL-CLOSURE-AUDIT-REPORT.md` (`ff66e535…`).
- **التحقّق:** full suite **2884 passed**؛ A0=17، A1=34، A2=50، A4=44، A0–A4=308، A3/F1=65؛
  frontend 219؛ pyflakes=0؛ bandit High=0/Med=17؛ pip_audit نظيف.
- **الحالة:** DONE (إغلاق موثَّق). لا commit/push/PR؛ لا تفعيل Autopush. لا تعديل كود/اختبار.
- **الخطوة التالية:** لا شيء مطلوب للإغلاق؛ (اختياري، بموافقة مالك منفصلة) مواءمة F-5 `>=` مع A2 `>`،
  أو إضافة علَم F7.

---

## OHB2-REPAIR-PLAN-01-RESOURCE-STAGING (2026-11-14)
- **الهدف:** جعل مسار إدخال/تخزين المرفقات المحلي **محدود الموارد ومقاومًا للفشل** بلا تغيير
  المعمارية أو سياسة المرفقات (A0–A4). أربع إصلاحات مرتّبة: FIX-01 … FIX-04.
- **خط الأساس (متحقَّق منه فعليًّا):** الفرع `agent/ohb2-repair-plan-01-resource-staging`،
  HEAD قبل التعديل `02807b155e355f40352fe5e43967c58eea71162e`. الشجرة كانت نظيفة (مفيش
  تعديلات غير متعلّقة). مجموعة الاختبارات الكاملة: **1 failed** (`test_deploy_manifest.py::
  test_documented_manifest_is_import_sufficient` — فشل **قائم سابقًا** لا علاقة له بالمهمة)،
  2899 passed. pyflakes=0.
- **FIX-01 (بثّ التنزيل بسقف صلب):** `bot/handlers.py::_download_attachment_chunks` بقت تقرا
  من شبكة تيليجرام **على قطع** (`client.stream` + `aiter_raw`، `Accept-Encoding: identity`)
  عبر عميل httpx داخل طلب PTB، وتتوقّف فورًا عند تجاوز السقف (ترفع `AttachmentTooLargeError`).
  مسارات بديلة: ملف محلي (سيرفر Bot API) ⇒ قراءة متدفّقة مقيّدة (`_read_local_capped`)؛ غير
  كده قراءة كاملة بسقف صلب. ترفض 3xx/`Content-Encoding` غير `identity` (نفس سياسة القراءة
  المحدودة القائمة). `AttachmentService.accept` بترجم `AttachmentTooLargeError` ⇒ `REJECTED_SIZE`.
- **FIX-02 (حصر التنزيلات المتزامنة):** semaphore على مستوى العملية (`MAX_CONCURRENT_DOWNLOADS=4`)
  في `bot/handlers.py`، مربوط بحلقة الأحداث الجارية. الحصر في طبقة الـ handler (حيث التنزيل
  الفعلي) — **مفيش** `asyncio`/عامل/مُجدول جديد في `bot/attachments.py` (حراسة A4).
- **FIX-03 (سقوف الـ staging):** `MAX_ITEMS_PER_BATCH=10` و`MAX_STAGING_TOTAL_BYTES=64 MiB`
  (PROVISIONAL). `StagingStore.__init__` بقى يقبل `max_items_per_batch`/`max_total_bytes`؛
  `quota_block(batch_id, extra_items=…)`؛ `staging_total_bytes(root)`؛ `store()` بيفرض السقفين
  قبل أي كتابة/صف ويرجّع `StageStatus.REJECTED_QUOTA` (فشل مغلق، بلا كتابة جزئية). رد handler
  مخصّص `ATTACHMENT_QUOTA_TEXT`.
- **FIX-04 (فرض الصلاحية يفشل مقفولًا):** `ensure_staging_root` بقى يرفض (`StagingError`) لو
  `chmod` فشل أو الصلاحية لسه مش `0700` بعد الفرض — بدل الابتلاع الصامت.
- **الاختبارات:** `tests/test_repair_plan_01_resource_staging.py` (20 اختبار: سقوف، فشل مغلق
  للصلاحية، بثّ عبر سوكيت TCP حقيقي، 3xx/ترميز، ترجمة `accept`، حصر التزامن، رد handler).
- **التحقّق:** full suite **2918 passed / 1 failed** (نفس الفشل القائم سابقًا فقط)؛
  اختبارات المرفقات A1/A2/A4/Schema/Rejection + الجديدة **181 passed**؛ pyflakes=0؛
  bandit High=0 (Medium=17 كما الأساس)؛ pip_audit نظيف؛ frontend 223 passed.
- **افتراضات:** القيم `MAX_ITEMS_PER_BATCH`/`MAX_STAGING_TOTAL_BYTES` مؤقّتة (PROVISIONAL،
  متحفّظة وقابلة للعكس) لحد قرار D-12. سقف البايت للتنزيل = `store.max_bytes` (مصدر واحد).
  حصر التزامن في طبقة الـ handler إلزامي لأن حراسة A4 تمنع `asyncio` في `bot/attachments.py`.
- **الحالة:** DONE محليًّا. **لا** commit/push/PR/merge (تعليمة المهمة صريحة). لا تغيير في
  المعمارية أو قرارات المالك أو `concurrent_updates(True)`.
- **الخطوة التالية:** دفع الفرع `agent/*` (بإذن) ليتحقّق CI، أو ضبط قيم السقوف عند حسم D-12.

---

## OHB2-REPAIR-PLAN-01-REVIEW-FINDINGS (2026-11-14)
- **الهدف:** إصلاح نتائج المراجعة المستقلة `OHB2-REVIEW-PLAN-01-RESOURCE-STAGING`
  (الحكم السابق `NEEDS_CHANGES`) — **بلا** إعادة تنفيذ FIX-02/FIX-04 (اتأكّد إنهم سليمين)
  و**بلا** تغيير المعمارية أو سياسة المرفقات (A0–A4).
- **خط الأساس (متحقَّق منه فعليًّا):** الفرع `agent/ohb2-repair-plan-01-resource-staging`؛
  HEAD `02807b155e355f40352fe5e43967c58eea71162e` (نفسه). الشجرة كانت **غير نظيفة**:
  `M .agent/PROGRESS.md`، `M bot/attachments.py`، `M bot/handlers.py`،
  `?? tests/test_repair_plan_01_resource_staging.py` — كلها من تنفيذ Repair Plan 01
  (عمل غير مُودَع، **مش** تعديلات مستخدم غريبة). لا حاجة لأي عملية Git مدمِّرة.
- **الحكم على الإصلاحات الأربعة الأصلية (بالتنفيذ لا بالقراءة فقط):** FIX-01 **سليم**،
  FIX-04 **سليم**، FIX-02 **سليم لكن غير مؤثّر إنتاجيًّا** (الـ poller الواحد يسلسل التحديثات
  عبر `process_updates` + `queue.join()`)، FIX-03 **فيه عيوب صحّة/فعالية مؤكّدة**.

### FIX-R01 — تعطيل فرض حصص D-12 غير المعتمَدة افتراضيًّا (Option A)
- **العيب:** فرض حصص كمّية (`MAX_ITEMS_PER_BATCH=10`، `MAX_STAGING_TOTAL_BYTES=64 MiB`)
  كـ**افتراضي مفعّل** بينما D-12 **غير محسوم** (`غير محسوم`، القيم **PROVISIONAL/NOT APPROVED**)
  ⇒ فرض سياسة منتج غير معتمَدة.
- **الإصلاح:** الافتراضيات بقت `None` = **معطّل**؛ القيم الرقمية محفوظة كمرجع فقط. لا أي مسار
  env/config يفعّلها ضمنيًّا (تأكيد: `Config` بلا مفاتيح حصص). التفعيل يتطلّب تمرير حدّ صريح
  من كود معتمَد. سقف الملف الواحد (3 MiB) **مستقلّ ومفعّل دائمًا**. D-12 يفضل غير محسوم.
- **الأدلّة:** `tests/test_repair_plan_01_review_findings.py` (25 ملف ⇒ كلهم `stored`؛ جدول
  الحدود؛ التفعيل الصريح يعمل؛ فحوص النوع/الصلاحية/الملكية سليمة).

### FIX-R02 — تصحيح محاسبة العناصر (الموارد الفعلية vs السجل التاريخي)
- **العيوب المؤكّدة:** (أ) العناصر المرفوضة تستهلك حصّة العدد (3 رفضات + سقف 3 ⇒ رفض صالح)؛
  (ب) الصفوف **غير محدودة** (السقف يرفض فقط ولا يحدّ الصفوف: سقف 3، 25 رفع ⇒ 25 صفًّا).
- **الإصلاح:** المحاسبة بقت على **الملفات الفعلية على القرص** (`_batch_active_files` بـ`lstat`
  بلا تتبّع symlink، بمسارات آمنة) ⇒ العنصر المرفوض/المنتهي/المكنوس (بلا ملف) **ما بيحجبش**
  قبولًا صالحًا. الصفوف التاريخية تفضل **محفوظة** (مفيش حذف لتمرير الحصّة). `extra_items=1`
  دايمًا (ملف العنصر الجديد لسه مش موجود — O_EXCL، توكن جديد).
- **الأدلّة:** رفضات متكرّرة ⇒ قبول صالح؛ `reaped` يحرّر السعة؛ القبول المتزامن (12 مهمة على
  اتصال SQLite حقيقي) ⇒ 3 stored / 9 rejected بالظبط؛ السجل التاريخي محفوظ.

### FIX-R03 — تصحيح السقف الكلي + تفاعل الانتهاء  ⚠️ **ملغى/مُستبدَل (2026-11-14، R-3)**
- **العيب المؤكّد:** الكنس (`AttachmentReaper`) كان **عند الإقلاع فقط** (`bot/app.py`) ⇒ بايتات
  الدفعات المنتهية تفضل على القرص وتحجب الرفع الجديد لحد إعادة التشغيل.
- **الإصلاح (اتشال):** `StagingStore.opportunistic_cleanup(now=…)` — كنس **متزامن** عند حدّ الإدخال
  (`AttachmentService.accept`، بساعة `now` المتّسقة)، **يعيد استخدام** `AttachmentReaper.sweep`
  الموجود (**مفيش** عامل/مجدول/عملية/مالك قاعدة جديد)، ومربوط بـ`quota_enabled` ⇒ **no-op**
  افتراضيًّا (الحصص معطّلة). المحاسبة على الملفات الفعلية ⇒ **فشل الحذف ما بيحرّرش حصّة كاذبًا**.
- **الأدلّة:** رفع بعد TTL ينجح (كان `REJECTED_QUOTA`)؛ الحيّ لا يُلمَس؛ ملف غير مرتبط لا يُحذف؛
  idempotent؛ فشل الحذف ⇒ الحصّة تفضل صحيحة؛ كنس الإقلاع (A4) لسه شغّال.

### FIX-R04 — سقف صلب على **كل** مسار تنزيل (المسار البديل)  ⚠️ **ملغى/مُستبدَل (2026-11-14، R-1/R-2)**
- **العيب المؤكّد:** المسار البديل (بلا URL/ملف محلي) كان بيلمّ الملف **كاملًا** في `io.BytesIO`
  غير محدود ثم يفحص السقف ⇒ لمّ غير محدود ممكن (حتى 20 MiB من سقف PTB) قبل الفحص.
- **الإصلاح (اتشال):** `_CappedByteSink` (حوض بسقف صلب) يُمرَّر لـ`download_to_memory` ⇒ يرفض فورًا أي
  كتابة تتجاوز السقف (`AttachmentTooLargeError`). أي فشل نقل في البديل ينتشر كـ`StagingError`
  (نفس عقد المسار الأساسي: فشل مُسجّل، مش نجاح كاذب).
- **الأدلّة:** سقف مطابق يمرّ، +1 بايت يُرفض؛ البديل الكبير يرفض أثناء الاستلام بلا لمّ كامل؛
  فشل النقل ينتشر؛ `accept` يترجمه `REJECTED_SIZE`.

### FIX-R05 — توضيح جدول الحدود (توثيق)
- أُضيف **جدول الحدود** في توثيق `bot/attachments.py` (مفعّل/معطّل/بانتظار الموافقة) +
  `max_bytes_per_batch` (تصميم مُهيّأ، معطّل افتراضيًّا، `byte_quota_block`) — **بلا** فرض
  أي قيمة جديدة غير معتمَدة.

### التحقّق (أوامر ونتائج فعلية)
- `python -m pytest -q --deselect tests/test_deploy_manifest.py` ⇒ **2950 passed**، 6 deselected
  (132s). الخط الأساس قبل التغيير: `1 failed, 2919 passed`. عدد اختبارات الملفين الجديدين:
  20 + 36 = **56 passed**.
- `test_deploy_manifest::test_documented_manifest_is_import_sufficient` ⇒ **1 failed** —
  فشل **قائم سابقًا** (بيئة: subprocess معزول يخفي `telegram`) — **مش انحدار**.
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ exit **0**.
- `node --test tests/frontend/*.test.js` ⇒ **223 pass / 0 fail**.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0** (Medium 17، Low 5 — كما الأساس).
- `python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.
- حراسة A4 (`tests/test_attachment_cleanup_expiration_a4.py` 44/44): مفيش `asyncio` في
  `bot/attachments.py`، والكنس من hook الإقلاع **الموجود** فقط — لسه سليمة.

### Assumptions / decisions
- **Option A** لتجاوز D-12: تعطيل الفرض افتراضيًّا مع حفظ الآلية (تفسير محافظ وقابل للعكس).
- الكنس الانتهاكي **متزامن** ومربوط بالمخزن (احترام حراسة A4: لا `asyncio` في `attachments.py`).
- لم أُعدّل `concurrent_updates(True)` ولا أي مسار مرفوض/ملكية/امتداد/magic/ترتيب صف-أولًا.
- الحصص المعطّلة افتراضيًّا ⇒ **مفيش** تغيير سلوكي في الإنتاج (نفس السلوك المرصود قبل الإصلاح
  باستثناء التصحيحات: المسار البديل المقيّد، والكنس الانتهاكي عند تفعيل الحصص).
- لم أُعدّل الملفات في مرحلة المراجعة؛ التعديلات دي في مرحلة التنفيذ فقط.

### الحالة
- **PARTIAL / يحتاج مراجعة مستقلة.** التنفيذ + الاختبارات + البوابة مكتملة محليًّا. **لا**
  commit/push/PR/merge/نشر/تفعيل Autopush (تعليمة المهمة صريحة).
- **الخطوة التالية:** طلب مراجعة عدائية مستقلة (جلسة منفصلة) على الشجرة الحالية قبل أي دفع.

## OHB2-REPAIR-PLAN-01-FIX-R04-FALLBACK-BOUNDED-DOWNLOAD (2026-11-14)

**النطاق:** معالجة نتائج المراجعة المستقلّة `OHB2-REVIEW-PLAN-01-REVIEW-FINDINGS`
(`NEEDS_CHANGES`) — الحاجب **R-1** أولًا، ثم R-2/R-3/R-4/R-5. بلا تغيير المعمارية أو
سياسة المرفقات (A0–A4). العمل على `agent/ohb2-repair-plan-01-resource-staging`.

### معايير القبول
1. المسار البديل غير المحدود (`File.download_to_memory`) **مرفوض صراحةً** — مفيش أي استدعاء
   في `bot/handlers.py`، والرفض **قبل** أي لمّ كامل (fail closed، `StagingError`).
2. المسارات المقبولة فقط بحدّ فعلي على البايتات المستلمة: بثّ HTTPX (على قطع) + قراءة ملف
   محلي مقيّدة. كلاهما باختبارات على السقف 3 MiB (مطابق يمرّ، +1 يرفض).
3. R-3: نقطة الكنس عند الإدخال **اتشالت** (نقطة استدعاء غير معتمَدة في A4)؛ كنس الإقلاع محفوظ.
4. R-4: بناء `AttachmentReaper` الغامض (بلا `store`/`db_path`) ⇒ `StagingError` (مفيش جذر نسبي صامت).
5. R-5: توثيق جدول الحدود + مسارات الاستلام مصحَّح في `bot/attachments.py`.
6. بلا انحدار: كل الاختبارات تفضل خضراء ما عدا الفشل القائم سابقًا `test_deploy_manifest`.

### ما اتعمل
- **R-1/R-2 (حاجب):** شيل المسار البديل `download_to_memory` من `_download_attachment_chunks`
  (`bot/handlers.py`) + شيل `_CappedByteSink`. المسار الأساسي (بثّ HTTPX) + القراءة المحلية
  المقيّدة فقط. حالات بلا مسار محدود (URL بلا عميل بثّ، أو بلا ملف محلي) ⇒ `StagingError` فورًا.
- **R-3 (بوابة معمارية):** شيل `StagingStore.opportunistic_cleanup` + نقطة ندائها في
  `AttachmentService.accept` (كانت نقطة استدعاء إضافية غير معتمَدة في A4). كنس الإقلاع
  (`bot/app.py`) محفوظ كما هو.
- **R-4:** `AttachmentReaper.__init__` بيمنع البناء بلا `store`/`db_path` (`StagingError`).
- **R-5:** توثيق `bot/attachments.py` (جدول الحدود + مسارات الاستلام + ملاحظة تنشيط الحصص
  الكلّية المستقبليّة محتاجة استراتيجية كنس معتمَدة — R-3).
- **الاختبارات:** أُعيد كتابة أقسام FIX-R03/FIX-R04 في `tests/test_repair_plan_01_review_findings.py`
  (37 اختبارًا): رفض البديل بلا نداء `download_to_memory`، إثبات سلوك PTB 22.8 الحقيقي
  (`write()` مرّة واحدة بالرد الكامل)، سقف 3 MiB الفعلي، الإلغاء ينتشر، R-3/R-4.
  تحديث `tests/test_attachment_batch_lifecycle_a2.py` (الـ harness بقى بمسار ملف محلي حقيقي
  بدل البديل الملغى).

### التحقّق (أوامر ونتائج فعلية)
- `python -m pytest -q` ⇒ **1 failed, 2956 passed** (138s). الفشل الوحيد
  `test_deploy_manifest::test_documented_manifest_is_import_sufficient` **قائم سابقًا**
  (مؤكَّد على HEAD نضيف عبر `git archive` ⇒ يفشل كذلك؛ سببه بيئة: `import telegram` مفقود
  في subprocess معزول) ⇒ **مش انحدار**.
- حِزَم مركّزة: `test_repair_plan_01_resource_staging` + `test_repair_plan_01_review_findings`
  + `test_attachment_cleanup_expiration_a4` + `test_attachment_batch_lifecycle_a2` +
  polling/ack/duplicate/real_http ⇒ **275 passed**.
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ exit **0**.
- `node --test tests/frontend/*.test.js` ⇒ **223 pass / 0 fail**.
- `python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0** (Medium 17، Low 5 — كما الأساس).

### Assumptions / decisions
- **R-1 محسوم بـ fail-closed** (رفض البديل) بدل محاولة تقييده: PTB 22.8 بتلمّ الرد كامل ثم
  `write()` مرّة واحدة ⇒ مايصحّش نعتبره سقفًا صلبًا (مُوثَّق ومُختبَر). ده أصغر تغيير آمن وقابل للعكس.
- **R-3:** احترام قيد A4 (الكنس من hook الإقلاع الموجود فقط) ⇒ شيل نقطة الكنس عند الإدخال بدل
  إضافتها في نقطة غير معتمَدة.
- **R-4:** رفض مغلق بدل اختيار جذر نسبي صامت (يحافظ على مسار hook الإقلاع الصريح).
- لم أُعدّل `concurrent_updates(True)`، ولا فحوص الامتداد/magic/الملكية، ولا ترتيب row-first،
  ولا أي سلوك fail-closed قائم.

### الحالة
- **PARTIAL / ينتظر مراجعة عدائية مستقلة.** التنفيذ + الاختبارات + البوابة مكتملة محليًّا.
  **لا** commit/push/PR/merge/نشر/تفعيل Autopush (تعليمة المهمة صريحة).
- **الخطوة التالية:** مراجعة عدائية مستقلة (جلسة منفصلة) على الشجرة الحالية قبل أي دفع.

---

## OHB2-REPAIR-PLAN-02-ATTACHMENT-LIFECYCLE (2026-11-14)

**النطاق:** تنفيذ أربع مهام على مسار الإدخال/التخزين المحلي للمرفقات بلا تغيير المعمارية
أو سياسة المرفقات (A0–A4): `LIFE-01` كنس انتهاكي محدود، `LIFE-02` تعافي عند حدود row-first،
`LIFE-03` مفتاح إيقاف استقبال المستندات، `LIFE-04` تكامل دورة الحياة من طرف لطرف.
**الفرع:** `agent/ohb2-repair-plan-02-attachment-lifecycle` (من `main` = `f6c0f24`).
**بلا** commit/push/PR/merge/نشر/تفعيل Autopush (تعليمة المهمة صريحة).

### معايير القبول (متحقَّقة)
1. LIFE-01: كنسة محدودة/مخنوقة من **tick عامل موجود** (`Watcher`) — مفيش عامل/مجدول/عملية/
   مالك قاعدة جديد؛ مفيش نقطة كنس عند الإدخال (R-3 قائم).
2. LIFE-02: عند كل حدّ متين (صف pending ⇒ كتابة ⇒ تحقّق ⇒ stored ⇒ نتيجة) الحالة آمنة قابلة
   للتعافي؛ عمره ما ينتج نجاح كاذب؛ دليل الهوية ينجو؛ idempotent.
3. LIFE-03: مفتاح مستقلّ `ATTACHMENT_DOCUMENT_INTAKE_ENABLED` (افتراضيًا مفعّل = سلوك محفوظ)؛
   عند الإيقاف ⇒ رفض صادق **قبل** أي `get_file`/تنزيل/صف/ملف/نداء OpenHands/outbox، والرد
   `explicitly_ignored`؛ ما بيعطّلش النص/الأزرار/Mini App ولا رفض الوسائط غير المدعومة.
4. LIFE-04: مسار تكامل حقيقي يربط الاستقبال ⇒ التخزين ⇒ الانتهاء ⇒ الكنس ⇒ التعافي.

### ما اتعمل (الملفات)
- `bot/attachments.py`: `OpportunisticSweeper` (غلاف رقيق: خنق زمني + حرس إعادة دخول،
  **متزامن** بلا `asyncio`، فشل يُسجَّل ولا يُبلَّغ كنجاح، الزمن ما يتقدّمش عند الفشل ⇒ إعادة
  محاولة) + ثابت `OPPORTUNISTIC_SWEEP_MIN_INTERVAL_SECONDS=60.0` + تحديث التوثيق.
- `bot/watcher.py`: معامل اختياري `opportunistic_sweeper`؛ نداء `maybe_sweep()` في بداية
  `tick` **الموجود** (None ⇒ السلوك السابق بالظبط).
- `bot/app.py`: نفس الـ `AttachmentReaper` بيتلفّ في `OpportunisticSweeper` ويُمرَّر للمراقب
  (مفيش عامل/مالك قاعدة جديد).
- `bot/config.py`: `attachment_document_intake_enabled: bool = True` + قراءة
  `ATTACHMENT_DOCUMENT_INTAKE_ENABLED` عبر `_parse_bool` (قيمة غلط ⇒ `ConfigError`).
- `bot/handlers.py`: `ATTACHMENT_INTAKE_DISABLED_TEXT` + بوابة إيقاف مبكّرة في `handle_attachment`.
- `.env.example`: توثيق `ATTACHMENT_DOCUMENT_INTAKE_ENABLED`.
- الاختبارات الجديدة: `tests/test_repair_plan_02_life01_opportunistic_cleanup.py` (16)،
  `..._life02_crash_recovery.py` (21)، `..._life03_intake_kill_switch.py` (23)،
  `..._life04_lifecycle_e2e.py` (9) = **69 اختبارًا**.

### التحقّق (أوامر ونتائج فعلية)
- `python -m pytest -q` ⇒ **1 failed, 3025 passed** (154s). الفشل **قائم سابقًا**:
  `test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` (بيئة: subprocess
  معزول يخفي `telegram`) — **مش انحدار**. الخط الأساس: `1 failed, 2956 passed` (+69 = 3025).
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ exit **0**.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0** (Medium 17، Low 5 — كما الأساس).
- `python -m pip_audit -r requirements-dev.txt` ⇒ **No known vulnerabilities found**.
- `node --test tests/frontend/*.test.js` ⇒ **223 pass / 0 fail**.
- حراسة A4 (44) + R-3 guard + كل اختبارات المرفقات ⇒ خضراء.

### Assumptions / decisions
- **LIFE-01:** نقطة الكنس المعتمَدة = **tick عامل موجود** (`Watcher`) — منصوص عليها في A4
  staged plan (سطر 718–720: «hook موجود **and/or** tick عامل موجود»). ما لمستُ `accept()` ولا
  أضفتُ `opportunistic_cleanup` (R-3 قائم). الثابت الزمني (60ث) ثابت بلا مفتاح إعداد جديد.
- **LIFE-02:** لا تغيير كود — الفحص أثبت أن ترتيب row-first، وسم DB-أولًا، ورفض الكتابة
  المقيّد، وتحقّق magic، وحفظ الهوية، و`ON DELETE RESTRICT` كلها صحيحة قائمة. أضفتُ تغطية فقط.
- **LIFE-03:** افتراضي مفعّل (أصغر تغيير، قابل للعكس، بلا تغيير سلوك إنتاجي).
- **LIFE-04:** لا تغيير كود — تكامل فقط.

### الحالة
- **PARTIAL / ينتظر مراجعة عدائية مستقلة.** التنفيذ + الاختبارات + البوابة مكتملة محليًّا.
  **لا** commit/push/PR/merge/نشر/تفعيل Autopush.
- **الخطوة التالية:** مراجعة عدائية مستقلة (جلسة منفصلة) على الشجرة الحالية قبل أي دفع.

---

## OHB2-REPAIR-PLAN-02-LIFE01-F1-F2-RACE-AND-RETRY (2026-11-14)

**الفرع:** `agent/ohb2-plan02-life01-race-retry-fix` من `origin/main` = `25ec46b654b8c2ab3a32f06a1d3be34d3dbf6be8`
(الخط الأساس المُبلَّغ). **ممنوع** لمس `main` أو أي دفع/PR/نشر (تعليمة المهمة صريحة).

### معايير القبول
1. F1: كنسة رجّعت `SweepReport(errors>0)` **ما تتقدّمش** ختم آخر نجاح؛ الاستثناء كذلك؛ فقط `errors==0` يتقدّم؛ إعادة المحاولة محدودة وموثّقة (ختم «آخر محاولة» منفصل).
2. F2: عنصر `reaped` ما يرجعش `stored`؛ دفعة `expired` ما تقبلش تخزينًا متأخّرًا؛ الانتقال النهائي **ذرّي** مع فحص الدفعة الأب؛ كتابة متأخّرة مرفوضة ما تسبّبش ملف يتيم؛ **مفيش** إحياء سباقي.
3. المسارات النشطة الصحيحة تتخزّن عادي؛ التكرار/idempotency/T0/الهوية محفوظة.
4. اختبارات سباق حتمية (A/B/C) + اختبار ربط `app._post_init` الحقيقي.
5. البوابات كاملة + بلا انحدار معماري (R-3، A4، Plan 01).

### Root cause (مؤكَّد من الكود)
- **F1:** `OpportunisticSweeper.maybe_sweep()` (bot/attachments.py) بيحدّد `self._last_run_at = mono`
  **بعد أي رجوع** من `sweep()` — حتى لو `report.errors>0` (وده مش استثناء؛ `sweep()` بيمسك
  أخطاء القاعدة ويرجّع تقريرًا). ⇒ «فشل» بيتعامل كنجاح والخنق بيتطبّق ⇒ مفيش إعادة محاولة.
- **F2:** `StagingStore.store()` بيعمل `set_attachment_item_status(item, stored)` **غير مشروط**
  (بس `WHERE item_id`)، بلا فحص حالة الدفعة الأب. لو الكنس (LIFE-01 من tick المراقب) وسم
  الدفعة `expired` والعنصر `reaped` أثناء نافذة التنزيل غير المتزامنة، الكتابة المتأخّرة
  بترجّع العنصر `stored` **جوّه دفعة منتهية** ⇒ إحياء.

### خطة التنفيذ
1. اختبارات فاشلة تُثبت F1/F2 على الكود الحالي.
2. إصلاح F1 (ختم آخر نجاح + ختم آخر محاولة منفصل + إعادة محاولة محدودة).
3. إصلاح F2 (CAS ذرّي: عنصر `pending` **و** دفعة أب `pending` **و** غير منتهية؛ رفض متأخّر + تنظيف الأثر المملوك).
4. اختبار ربط `app._post_init`.
5. البوابات كاملة + مراجعة ذاتية.

---

## نتيجة التنفيذ (OHB2-REPAIR-PLAN-02-LIFE01-F1-F2) — 2026-11-14

**الحالة:** DONE (محليًّا) — **مفيش** دفع/PR/دمج (تعليمة المهمة). الفرع:
`agent/ohb2-plan02-life01-race-retry-fix` من `25ec46b`.

### التغييرات
- `bot/db.py`: `try_mark_attachment_item_stored(item_id, *, size_bytes, staging_token)`
  — **CAS ذرّي** (`BEGIN IMMEDIATE`) يحدّث العنصر `pending ⇒ stored` **بشرط** العنصر
  `pending` **و** الدفعة الأب `pending` (فحص `EXISTS` جوّه نفس الـ`UPDATE`، على نفس اتصال
  القاعدة الوحيد). بيمنع الإحياء السباقي. ما بيلمسش `t0`. `set_attachment_item_status` ما
  اتشالش (لسه مستخدَم/متوقّع في الاختبارات الأخرى).
- `bot/attachments.py`:
  - `OpportunisticSweeper`: ختم **آخر نجاح** (`_last_success_at`) منفصل عن ختم **آخر
    محاولة** (`_last_attempt_at`). الفشل (استثناء أو `errors>0`) **ما يتقدّمش** ختم النجاح؛
    الخنق بيتطبّق على آخر محاولة ⇒ إعادة محاولة **محدودة** (مفيش حلقة ضيّقة). property
    `last_success_at` للرصد.
  - `StagingStore.store()`: الخطوة (4) بتستخدم الـ CAS الجديد بدل التحديث غير المشروط؛
    الرفض ⇒ `DB_FAILED` + حذف الملف المُملوك (fail closed، بلا ادّعاء نجاح).

### الأدلّة (أوامر ونتائج حقيقية)
- إثبات F1/F2 على السلوك القديم (سكربت scratch، مش متعقَّب): القديم ⇒ `last_success_at`
  اتقدّم مع `errors>0` (**True**)؛ العنصر `reaped` رجع `stored` جوّه دفعة `expired`
  (**True**). الجديد ⇒ مرفوض.
- اختبارات جديدة: `test_repair_plan_02_life01_f1_retry.py` (10)،
  `test_repair_plan_02_life01_f2_race.py` (13)، `test_repair_plan_02_life01_app_wiring.py` (3).
  سباق A بيثبت إن **السلوك القديم** كان بيعمل إحياء (item=stored, batch=expired) عبر
  `Watcher.tick` الحقيقي.
- تحديث 3 اختبارات قديمة كانت بتثبّت السلوك المعطوب/أسماء قديمة (a1، life02، life01 retry).
- `python -m pytest` الكامل: **1 failed, 3051 passed** — الفشل الوحيد
  `tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient`
  (**قبل المهمة كذلك**؛ سببه بيئي: الاعتماديات في user-site و`HOME` مقطوع في الـ subprocess
  ⇒ `ModuleNotFoundError: telegram`. اتأكّد بإعادة التشغيل مع `HOME` الحقيقي ⇒ OK).
- `node --test tests/frontend/*.test.js`: **223 pass / 0 fail**.
- `python -m pyflakes bot/ automation/ main.py tests/`: نظيف (exit 0).
- `python -m pip_audit -r requirements-dev.txt`: No known vulnerabilities.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613`: **High: 0** (زي الخط الأساس).
- البوابات المحورية (attachment a1–a4 + life01–04 + plan01): **340 passed**.

### الافتراضات والقرارات
- الفحص بالحالة (`status`) للدفعة الأب أدق من فحص المهلة (`t0`): الكنس بيسجّل `expired`
  قبل `reaped`؛ فحص المهلة بالوقت كان هيرفض تخزينًا شرعيًّا لدفعة **لسه `pending`** (وقّتت
  منتهية) — فحص الحالة هو القرار النهائي الصح.
- الفشل الجزئي (`errors>0`) يُعامل كفشل (مش نجاح) لإعادة المحاولة والرصد.
- ما اتلمستش `concurrent_updates(True)`، فحوصات الامتداد/magic/الملكية/الرفض الآمن/ترتيب
  الصفوف، ولا أي قرار معماري.

### بوابة الاعتماد (مطلوبة — قبل أي دفع/PR/دمج/نشر)
لا دفع/PR/دمج/نشر في هذه المهمة. الخطوة التالية **مراجعة عدائية مستقلة للقراءة فقط** على
الفرع `agent/ohb2-plan02-life01-race-retry-fix` (نفس أسلوب LIFE-01). البرومبت الجاهز في
`docs/reviews/OHB2-REPAIR-PLAN-02-LIFE01-F1-F2-ADVERSARIAL-REVIEW-PROMPT.md`.

---

## OHB2-REPAIR-PLAN-03-DOCS-CI — تسوية واقعية لحالة P0 (إضافة مؤرَّخة، append-only)

**التاريخ:** 2026-11-14. **النوع:** إضافة واقعية فقط (factual append) — **مفيش إعادة كتابة
لتاريخ**، ومفيش تغيير لأي قرار مالك أو متطلّب محمي. المصادر: سجل قرارات المالك
(`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md`، D-09/D-09-R1/D-09-R2)، مقترح P0
(`docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` §§26–27)، وسجلات هذه المهمة.

**التسوية (تمييز لازم):**
1. **P0 اتفتح للتحقيق/إعادة الفتح** (`OHB2-P0-ATTACHMENT-WORKFLOW-REOPEN-AND-SECURE-COMPLETION`،
   2026-11-12؛ §27) — **قرار مالك صريح**.
2. **تصريح التحقيق/إعادة الفتح ≠ تصريح تنفيذ.** و**تصريح التنفيذ (D-09-R1، 2026-11-13) ≠ إتمام P0.**
   D-09-R2 (2026-11-13) صرّح **بتنفيذ محلي محدود لـ A0–A4** فقط.
3. **التسليم/الرفع البعيد للمرفقات لـ OpenHands لسه محجوب** — **مفيش مسار رفع آمن معتمد**
   (حاجز B1: مفيش اعتماد رفع محدود الصلاحية؛ B2: مفيش أصل agent-server ثابت موثوق؛ §27.2).
4. **P0 (الميزة الكاملة) لسه مش DONE/PASS/IMPLEMENTED/CLOSED.** اللي اتنفّذ **محليًّا** هو
   القبول المحلي/الـ staging/دورة الحياة **A0–A4** (بلا أي تسليم بعيد) + إصلاحات Plan 01/02.
   مرحلة **B** (التسليم البعيد) **غير مُصرَّح بها**.
5. **قرار Option D التاريخي والمتطلّبات الأصلية محفوظين كما هم** (بلا حذف/تضعيف). النصّ أعلاه
   «`BLOCKED / DEFERRED BY EXPLICIT PRODUCT DECISION`» يفضل **صحيحًا للتسليم البعيد**،
   ويُقرأ الآن مع هذه الإضافة: التنفيذ **المحلي** A0–A4 مُصرَّح به ومُنجَز محليًّا، والتسليم
   البعيد **لسه محجوب**.
6. **SW-02 يفضل `UNKNOWN / NEEDS SOURCE`** (انظر «Stage 5 / SW-02» أعلاه) — بلا تغيير.

**مرجع كود:** `bot/attachments.py` (`AttachmentService`/`StagingStore`/`AttachmentReaper`)،
`bot/db.py` (دفعات/عناصر المرفقات + `classify_attachment_routing`)، `bot/handlers.py`
(`handle_attachment`/`handle_unsupported_attachment`)، `bot/app.py` (فلاتر
`SUPPORTED_ATTACHMENT_FILTER`/`UNSUPPORTED_ATTACHMENT_FILTER`).

> ملاحظة: ده **توثيق فقط**؛ مفيش تغيير كود ولا قرار جديد ولا تصريح تنفيذ جديد.

---

## OHB2-EXECUTE-PLAN-04-MINIAPP-FRONTEND (2026-11-14)

### توضيح تعارض العنوان (مهم — مقروء من الأدلّة)
عنوان المهمة المرسل كان «OHB2-REPAIR-PLAN-01-RESOURCE-STAGING» (FIX-01..04)، لكن
**USER_CONTEXT** المرفق وصف المهمة الحالية بأنها «OHB2-EXECUTE-PLAN-04-MINIAPP-FRONTEND».
اتّضح إن **Plan 01 مُنفَّذ ومُودَع فعلًا عند HEAD** (`f6c0f24`، جدّ `9c8cf2e`) مع اختباراته
(`tests/test_repair_plan_01_*.py` = **57 passed**) ومسار تصحيح نتائج المراجعة (R-1..R-5).
سجل الذاكرة `.openhands/memory/2026-11-14.md` بيوثّق **نفس** نمط دمج العنوان/الـ USER_CONTEXT
في الجلسة السابقة (عنوان Plan 01 لكن USER_CONTEXT = Plan 03 ⇒ اتنفّذ Plan 03 = `9c8cf2e`).
⇒ القرار: تنفيذ **Plan 04** (الـ USER_CONTEXT الحيّ)، مع الإبلاغ الصريح عن حالة Plan 01.

### خط الأساس (متحقَّق منه فعليًّا)
- الفرع `main`، HEAD `9c8cf2e`، `origin/main` == local main، الشجرة **نظيفة** قبل تعديلاتي.
- البوابة قبل: pytest **1 failed / 3051 passed** (الفشل = `test_deploy_manifest.py::
  test_documented_manifest_is_import_sufficient` — **قائم سابقًا/بيئي**: `import main` في
  subprocess معزول بيفشل `ModuleNotFoundError: telegram`)، node **223 pass**، pyflakes exit 0.

### معايير القبول
1. UI-01: سلطة الواجهة الأمامية موثّقة بالأدلّة + اقتراح إزالة السقالة (بلا تنفيذ حذف).
2. UI-02: تحقّق HTTP حقيقي للرحلات الحرجة (مصادقة/كوكي/أصل/idempotency/ملكية).
3. UI-03: إصلاح سباق ترقيم الشاتات + إتاحة، مع اختبار انحدار مُثبَت.
4. UI-04: مصفوفة تكافؤ ميزات (route→service→db) بحالة واحدة لكل ميزة.
5. بلا كسر: كل الاختبارات القائمة تفضل خضراء ما عدا الفشل القائم سابقًا. بلا commit/push/PR.

### ما اتعمل (UI-01 → UI-04)
- **UI-01** — `docs/decisions/owner-briefs/OHB2-PLAN04-UI01-FRONTEND-AUTHORITY.md`: الواجهة
  الفعلية = `bot/web/static/` (vanilla، Starlette بنفس عملية البوت)؛ سقالة React/Vite الجذرية
  **غير مستخدمة** (صفر مراجع في كود/CI/`start.sh`؛ `src/App.tsx` فاضي؛ `package.json` = "react-example")
  و**تخالف** `docs/plan-openhandBot-2.md` §4.2. **اقتراح إزالة** موثّق — **لم يُنفَّذ** (خارج النطاق).
- **UI-02** — `tests/test_miniapp_http_journeys.py` (8 اختبارات، `Database` حقيقي + `OpenHandsClient`
  حقيقي فوق `httpx.MockTransport`): فشل مصادقة بلا كوكي، دورة حياة الكوكي (إنشاء/إبطال)، رحلة
  قراءة كاملة، `GET /status` إيجابي/سلبي، برومت idempotent عبر HTTP + polling، رفض الأصل،
  ربط المستودع (نجاح/أصل/مشوّه/مالك تاني)، 401 لغير المسجّل. **مفيش** مشغّل متصفّح (قرار موثّق).
- **UI-03** — `bot/web/static/app.js`: `loadChats(refresh, page)` بقى بيتزامن `state.chatsPage`
  مع رد السيرفر **بعد النجاح بس** (`data.page`)، و«المزيد» بيتقدّم للصفحة الجاية صراحةً مع
  وقف عند `has_more=false` (نمط R5-01 في الصندوق) ⇒ شيل سباق تخطّي الصفحة عند الضغط المزدوج.
  `bot/web/static/styles.css`: حلقة تركيز مرئية (`:focus-visible`).
  اختبارات: `tests/frontend/chats_pagination.test.js` (3) + `tests/frontend/a11y.test.js` (5).
- **UI-04** — `docs/MINI_APP.md` §15 (مصفوفة 12 ميزة بحالة واحدة + بوابة + تفويض + tombstone +
  حدود + حالة عملية + اختبارات)، §16 (مستويات تحقّق UI-02)، §17 (تغييرات UI-03).

### التحقّق (أوامر ونتائج فعلية)
- `python -m pytest -q` ⇒ **1 failed / 3059 passed** (150s). الفشل الوحيد **نفس** الفشل البيئي
  القائم سابقًا (`test_deploy_manifest`) ⇒ **مش انحدار**. (الأساس 3051 ⇒ +8 اختبار جديد، صفر انحدار.)
- `node --test tests/frontend/*.test.js` ⇒ **231 pass / 0 fail** (الأساس 223 ⇒ +8).
- `python -m pyflakes bot/ automation/ main.py tests/` ⇒ exit **0**.
- `python -m bandit -r bot/ automation/ main.py -lll -s B613` ⇒ High **0**.
- إثبات انحدار UI-03: على السلوك القديم `chats_pagination.test.js` = **3/3 fail**، بعده **3/3 pass**.
- `tests/test_repair_plan_01_*.py` ⇒ **57 passed** (تأكيد أن Plan 01 سليم ومُنفَّذ عند HEAD).

### Assumptions / decisions
- **تفسير تعارض العنوان:** نُفِّذ الـ USER_CONTEXT (Plan 04) — متّسق مع نمط الجلسة السابقة
  الموثّق في الذاكرة، ومع كون Plan 01 مُنفَّذًا فعلًا (إعادة تنفيذه = مخاطرة انحدار بلا فائدة).
- **مفيش مشغّل متصفّح:** المتصفّح الحقيقي = Telegram WebView فقط؛ المسارات الحرجة مغطّاة عبر
  حدود HTTP حقيقية + Node DOM-stub؛ سلوك WebView-only = **UNVERIFIED** صراحةً.
- **إزالة السقالة:** قرار مالك منفصل — موثّق فقط.
- لم أُعدّل `concurrent_updates(True)`، ولا المعمارية، ولا سياسة المرفقات، ولا أي سلوك fail-closed.

### الحالة
- **DONE محليًّا** (Plan 04). **لا** commit/push/PR/merge/نشر/تفعيل Autopush (تعليمة صريحة).
- **الخطوة التالية:** قرار مالك على إزالة سقالة React/Vite (بند UI-01 §4).

---

## OHB2-PLAN04-FINAL-LOW-FINDINGS-REMEDIATION (2026-11-14, محلي غير مُودَع)

**الهدف:** معالجة الـ3 نتائج LOW المؤكّدة من المراجعة المستقلة لـ Plan 04.

**ما تمّ (بلا commit):**
- **LOW-1 (كيبورد):** helper جديد `makeRowInteractive(li, activate)` في `app.js` (role=button +
  tabindex=0 + click→activate + keydown Enter/Space→activate مع `preventDefault`).
  طُبِّق على الصفوف التفاعلية الـ5: الإشعارات (`renderInboxRow`)، الشاتات، الملفات،
  المتابعات، المستودعات. صفوف «طلبات البدء»/الحذف غير التفاعلية **مااتغيّرتش**.
  اختبارات انحدار جديدة `tests/frontend/keyboard_rows.test.js` (9 اختبارات، سلوكية عبر
  أحداث حقيقية). مُثبَت إنه بيفشل على السلوك القديم (6/9 fail).
- **LOW-2 (أرقام قديمة):** `docs/MINI_APP.md` §16 و`docs/decisions/owner-briefs/OHB2-PLAN04-UI01-FRONTEND-AUTHORITY.md`
  — صُحّحت لأحدث قيم مقيسة بعد LOW-1: اختبارات Node **240**، `app.js` **1445** سطر.
- **LOW-3 (راوت):** `docs/MINI_APP.md` §15 صف 11 — `GET /operations/outbox|creation|deletions`
  → `GET /operations/outbox`·`/operations/creation`·`/operations/deletions/list` (مطابق `bot/web/app.py`).

**خارج النطاق (لم يُلمس):** INFO-1/INFO-2، متصفّح/WebView، سقالة React/Vite، المصادقة/التفويض/CSRF/الجلسة/tombstone،
`MINI_APP_ENABLED`، أي نشر/نشر إنتاجي، أي إعادة هيكلة.

**الحالة:** **DONE محليًّا — جاهز لمراجعة مستقلة** (قراءة فقط) في جلسة منفصلة. **لا** commit/push/PR/merge/نشر.

## OHB2-PLAN04-F1-NOTIFICATION-KEYBOARD-ACCESSIBILITY-REMEDIATION (2026-11-15, محلي غير مُودَع)

**الهدف:** معالجة F-1 (MEDIUM: صف الإشعار الكيبوردي بيتعارض مع أزرار الأرشفة/الحذف الجوّاه) و F-2 (LOW: dom-stub ما بيفقّسش الأحداث).

**خط الأساس:** `main` @ `9c8cf2eac7d5e7fe35ca5c6830341db91dd08fe2` (== origin/main)، 4 ملفات معدّلة + 5 غير متتبّعة، لا staged.

**ما تمّ (بلا commit):**
- **F-1:** `renderInboxRow` — الحاوية `<li>` بقت **بنيوية** (مفيش `role=button`/`tabindex`)، والفعل الرئيسي زر
  `<button type="button" class="row-main row-open">` **شقيق** لأزرار الأرشفة/الحذف (مش حاوية بتلفّهم). الاسم المتاح من
  نص الزر (عنوان + نوع + حالة قراءة). ما فيش `keydown` على الحاوية. ماوس/لمس: نقر الحاوية (target===li) بيفتح الإشعار،
  ونقر أي زر بيتعالج بمعالج الزر نفسه. `stopPropagation` اتشالت (ما بقتش لازمة — مفيش تداخل).
  `styles.css`: `.row-open` (تصفير تنسيق الزر) + حلقة تركيز.
- **F-2:** `tests/frontend/dom_stub.js` — `El.dispatch` بقى **يفقّس** (`bubbles`/`target`/`currentTarget`/`stopPropagation`/
  `preventDefault`/`defaultPrevented`)، و`click()` بيطلق حدث فقّاس.
- **اختبارات:** `keyboard_rows.test.js` — 12 اختبار F-1 جديد (دلالات + سلوك Enter/Space لكل زر + ماوس + no nested interactives).
- **LOW-2 صِيانة:** القيم المقيسة اتغيّرت بعد التعديل ⇒ حُدِّثت المراجع: اختبارات Node **240→250**، `app.js` **1450→1472**،
  الإجمالي **~2440** (`docs/MINI_APP.md` §17، owner brief).

**التحقّق:**
- `node --test tests/frontend/keyboard_rows.test.js` → **19/19 pass**.
- `node --test tests/frontend/*.test.js` → **250/250 pass**.
- `pytest tests/test_miniapp_http_journeys.py` → 8 passed؛ `pyflakes` → نظيف.
- `pytest -q` → **1 failed / 3059 passed** (الفشل الوحيد `test_deploy_manifest.py::test_documented_manifest_is_import_sufficient`
  — **خط أساس/بيئة مؤكَّد**: أُعيد على أرشيف `9c8cf2e` نظيف ⇒ يفشل بنفس السبب `ModuleNotFoundError: No module named 'telegram'`).
- `pip_audit` → No known vulnerabilities؛ `bandit -lll` → 0 High.
- **حساسية الاختبار (خارج المستودع):** إعادة البنية القديمة ⇒ **10/19 fail**؛ الـstub القديم (بلا فقاعة) + البنية القديمة
  ⇒ اختبار «Enter على الأرشفة مايفعّلش الصف» **ينجح زورًا** (يثبت الحاجة لـ F-2).
- **متصفّح حقيقي (chromium + CDP):** الصف `<li>` بلا role/tabindex، الفعل الرئيسي `<button>` قابل للتركيز بـ 0 عناصر
  تفاعلية متداخلة؛ Enter/Space على الفعل الرئيسي → read=1 detail=1؛ على الأرشفة → archive=1 فقط؛ على الحذف/التأكيد/الإلغاء
  → كل فعل مرّة واحدة، والفعل الرئيسي مااتفعّلش.

**خارج النطاق (لم يُلمس):** LOW-2 (راوت/أرقام — صِيانة فقط)، LOW-3، سقالة React/Vite، المصادقة/التفويض/CSRF/الجلسة/tombstone،
`MINI_APP_ENABLED`، أي نشر/نشر إنتاجي، أي إعادة هيكلة.

**الحالة:** **DONE — READY FOR INDEPENDENT REVIEW** (قراءة فقط) في جلسة منفصلة. **لا** commit/push/PR/merge/نشر.

## OHB2-REPAIR-PLANS-01-04-REMAINING-NOTES-REMEDIATION (2026-11-14, محلي غير مُودَع)

**الهدف:** معالجة الملاحظات الأربع الباقية من التدقيق التكاملي
`docs/reviews/OHB2-REPAIR-PLANS-01-04-FINAL-INTEGRATION-AUDIT.md` (N-1..N-4).

**خط الأساس:** `main` @ `9c8cf2e` (== origin/main)؛ 5 معدّلة + 6 غير متتبّعة (Plan 04 + تقرير التدقيق)؛ لا staged.

**ما تمّ (ملف واحد فقط: `bot/db.py`):**
- **N-1 (مُصلَح):** صُحّح التعليق القديم عند رأس مجموعة ثوابت الحالات (كان يقول «الحالات النهائية
  ما بتحجبش» — مناقض لـ D-34). أصبح يصف السلوك الفعلي: الحالات النهائية **بتحجب** (fail-closed،
  `TERMINAL_ASSOCIATED`/`TERMINAL_UNPROVEN`). تعليق فقط — صفر تغيير سلوك.
- **N-2 (أُزيل):** حُذف `ATTACHMENT_BATCH_TERMINAL_STATUSES` — مُثبَت أنه غير مُستخدَم (لا مرجع في
  أي ملف، لا `__all__`، لا حزمة/واجهة عامة، لا وصول ديناميكي، لا اختبار/توثيق). الكنس يستخدم
  `_TERMINAL` الخاصة به (قيم حرفية) بمعزل. الثوابت الأربعة المنفردة ما زالت مُستخدَمة.
- **N-3 (مؤكَّد بلا تغيير):** العضو `AttachmentRoutingState.TERMINAL` باقٍ كما هو (value=`terminal`)
  «للاستقرار فقط»، ولا يُنتجه التصنيف. لم يُعدَّل/يُحذف/يُعاد استخدامه.
- **N-4 (OWNER_DECISION_REQUIRED):** بوّابة مراجعة **سياسة D-34** نفسها (سجل القرارات §5 → D-34،
  البند I: «مراجعة عدائية مستقلة لـ D-34 قبل بدء التنفيذ»). الموجود هو مراجعة **التنفيذ**
  (`...CONSOLIDATED-IMPLEMENTATION...`, PASS_WITH_NOTES). السجل ما زال يسجّل «التنفيذ مستحقّ بعد
  مراجعة D-34» رغم أن D-34 مُنفَّذ على `main`. تحديث/إغلاق بوّابة قرار مالك **غير مُصرَّح به** ⇒
  لم أُعدّل أي مستند قرار؛ وثّقت الحاجة لقرار مالك.

**التحقّق (أوامر ونتائج فعلية، venv معزول `/tmp/ohb2_venv`):**
- `pytest tests/test_attachment_terminal_routing_remediation.py tests/test_attachment_batch_state_routing_f1_1a.py tests/test_attachment_cleanup_expiration_a4.py tests/test_attachment_message_identity_a3.py tests/test_attachment_intent_a3.py` ⇒ **171 passed**.
- Plan 01–04 + A2/A3/A4 + CI guards ⇒ **304 passed**.
- `pytest -q` (كامل) ⇒ **3060 passed / 0 failed** (مطابق للأساس).
- `pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit **0**.
- `pip_audit -r requirements-dev.txt` ⇒ «No known vulnerabilities».
- `bandit -r bot/ automation/ tools/ main.py -lll -s B613` ⇒ High severity **0**، exit 0.
- `node --test tests/frontend/*.test.js` ⇒ **250 pass / 0 fail**.
- فحص استيراد: `TERMINAL.value == "terminal"`، الثابت المحذوف غائب، `UNRESOLVED_STATUSES` سليم،
  والتصنيف ما زال يُنتج `TERMINAL_ASSOCIATED`/`TERMINAL_UNPROVEN`.

**خارج النطاق (لم يُلمس):** أي ملف آخر (Plan 04 العامل محفوظ)، أي سلوك D-34 وقت التشغيل، دلالات
المعاملات/الإقرار، `concurrent_updates(True)`، المعمارية، سياسة المرفقات، `MINI_APP_ENABLED`، سقالة React/Vite.

**الحالة:** **DONE_WITH_NOTES** — الإصلاح الكودي مكتمل؛ N-4 يبقى **OWNER_DECISION_REQUIRED**.
**لا** commit/push/PR/merge/نشر. جاهز لمراجعة مستقلة (قراءة فقط) في جلسة منفصلة.

## OHB2-D34-OWNER-DECISION-A-RECORD-AND-GATE-CLOSURE (2026-11-15, محلي غير مُودَع)

**الهدف:** تسجيل قرار المالك الصريح (**الخيار A**) على N-4 من التدقيق التكاملي ومراجعة الإصلاح، وإغلاق
بوّابة مراجعة D-34 وفقًا لذلك، وتحديث التوثيق الأدنى اللازم.

**قرار المالك (مسجَّل):** المالك **يقبل** مراجعة **تنفيذ D-34** المستقلة القائمة كـ**بديل كافٍ** عن
**مراجعة عدائية منفصلة لـسياسة D-34**، لغرض **استيفاء وإغلاق** بوّابة المراجعة المسجّلة. **إحلال/إعفاء
صريح** من إجراء المراجعة المنفصلة — **وليس** ادّعاءً بأن مراجعة سياسة منفصلة قد أُجريت.

**الملف المُعدَّل (وثيقة قرارات فقط):** `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md`
- **§5 → D-34/J (جديد):** سجل كامل لقرار الإحلال (الحالة/الإفصاح/المراجعة المُعتمَد عليها/حدود ما لا يغيّره).
- **§5 → D-34/I:** عُنوِن «تاريخي — استُوفي بـ`J`» (حُفِظ النصّ الأصلي؛ لم يُمحَ).
- **§7 (صف D-34 في مصفوفة الجاهزية):** أُضيفت حالة إغلاق البوّابة (مع إبقاء «التنفيذ مستحقّ» — سياسة فقط).
- **§1 (سجل حالة الوثيقة) + §9 (تذييل D-34) + §12 + التذييل الختامي:** إشارات مختصرة متّسقة للإغلاق.

**التمايز الحاسم:** **N-4 مُغلَق بإحلال صريح من المالك** — **لا** بإجراء مراجعة عدائية منفصلة للسياسة
(**لم تُجرَ**، ولا يجوز تمثيلها كمكتملة). المراجعة المُعتمَد عليها: `docs/reviews/OHB2-P0-A3-F1-CONSOLIDATED-IMPLEMENTATION-INDEPENDENT-REVIEW.md`
— الحُكم `PASS_WITH_NOTES`، النطاق = العمل **المُنفَّذ** لـ A3/F1، والجاهزية A3/F1 → A4 `SAFE TO PROCEED`.

**لم يُلمس (حدود محمية):** سياسة D-34 ومتطلّباتها؛ سلوك التنفيذ؛ توجيه D-32/D-34 والحالات النهائية/
fail-closed/المعاملات/الإقرار؛ المخطّط/القيم المُسلسَلة/انتقالات دورة الحياة؛ أي ADR؛ Plan 01–04؛ سقالة
React/Vite؛ `MINI_APP_ENABLED`؛ Autopush. **صفر تغيير في كود/اختبارات/مخطّط.**

**التحقّق (توثيقي):** مراجعة الـdiff الكامل؛ تأكيد دقّة سجل الخيار A؛ فحص اتّساق حالة البوّابة؛ بحث عن أي
صياغة فعّالة متبقّية تقول إن بوّابة مراجعة D-34 ما زالت معلّقة؛ تمييز التاريخي عن الحالي؛ تأكيد وجود
المراجعة المُعتمَد عليها؛ تأكيد عدم تغيّر أي كود/مخطّط (`git diff` يخصّ ملفات `.md` فقط).

**الحالة:** **DONE — READY FOR INDEPENDENT REVIEW** (توثيق فقط). **لا** commit/push/PR/merge/نشر.
الخطوة التالية: مراجعة مستقلة (قراءة فقط) تفحص الـdiff الفعلي وتتحقّق من اتّساق سجل القرارات.

## OHB2-EXECUTE-PLAN-05-SECURE-ATTACHMENT-DELIVERY-GATED-INVESTIGATION (2026-11-15، محلي غير مُودَع)

**الهدف:** تنفيذ **مراحل التحقيق** فقط لـ`OHB2-REPAIR-PLAN-05-SECURE-ATTACHMENT-DELIVERY` بالترتيب
الإلزامي UPLOAD-01 → UPLOAD-02 → UPLOAD-03 → UPLOAD-04، والتوقف عند أول بوّابة فاشلة. **ليس تنفيذًا.**

**الحالة الكلية:** **`BLOCKED`** — UPLOAD-01 **PASS** (يوجد مسار رفع مدعوم: `POST /api/file/upload/{path}`
على Agent Server v0.1.0)، لكن **UPLOAD-02 فشل** ⇒ توقّف UPLOAD-03/UPLOAD-04 (مُبوَّبان).

**الأدلّة الجوهرية (مصادر أولية، جُلبت 2026-11-15، بلا اعتماد/بلا استدعاء إنتاجي):**
- **Cloud V1** `app.all-hands.dev/openapi.json` = v**1.92.0**، 257 مسارًا؛ `upload/multipart/binary/FileContent` = **0**؛
  مسارات الملفات **قراءة فقط**؛ `send-message` = `anyOf[TextContent, ImageContent]` فقط (بلا نوع ملف).
- **Agent Server** `docs.openhands.dev/openapi/agent-sdk.json` = v**0.1.0**، 40 مسارًا؛ مسار الرفع الوحيد
  `POST /api/file/upload/{path}` (multipart `file`، `format: binary`)؛ `securitySchemes` **فارغ**.
- **الكود المصدري** (`OpenHands/software-agent-sdk` @ `2aae48b6…`): `_upload_file` فيه **بس** `is_absolute()`
  + `mkdir(parents=True)` ⇒ **بلا حصر مساحة عمل وبلا حدّ حجم**؛ `api.py` يحمّل كل الراوترات بمفتاح واحد
  (`check_session_api_key` = `X-Session-API-Key`) يشمل `execute_bash_command` و`…/secrets` ⇒ **مفتاح كامل الصلاحية**.
- **الأصل** (`OpenHands/enterprise` @ `7e8551f7…`): `conversation_url` من `exposed_urls[AGENT_SERVER]`
  = `runtime['url']`، و`_build_service_url` ينتج **path-mode أو subdomain-mode** ⇒ **لا نمط مضيف مستقر/موثَّق**.

**المُحصِّلات الحاجبة:** **B1** لا يوجد اعتماد رفع مقيَّد (المفتاح الوحيد = تنفيذ أوامر). **B2** لا يوجد
allowlist أصل موثوق ومستقر. (تحقّقنا المصدر: `file_router.py`، `api.py`، `dependencies.py`، `remote_sandbox_service.py`.)

**ما لم يُفعَل:** لا تنفيذ UPLOAD-04، لا عميل رفع، لا استخدام اعتماد كامل الصلاحية، لا استدعاء إنتاجي،
لا تغيير كود/مخطّط/قرار معتمَد، لا جدول/عامل/مالك SQLite جديد. `MINI_APP_ENABLED` وAutopush كما هما.

**الأثر (الملف الوحيد الجديد):** `docs/reviews/OHB2-REPAIR-PLAN-05-SECURE-ATTACHMENT-DELIVERY-INVESTIGATION.md`.

**التحقّق:** `git status --short` = الملف الجديد فقط؛ staged = فارغ؛ `.openhands/` لم يُمَس. **لا** commit/push/PR/merge/نشر.

**الخطوة التالية:** قرار مالك واحد مجمَّع على (B1) نموذج الاعتماد **و** (B2) allowlist الأصل، مع حلّ
D-10/D-11/D-14/D-15/D-16/D-22؛ حتى ذلك يبقى الرفض الآمن للمرفقات ساريًا (fail-closed).

## OHB2-REPAIR-PLAN-06-ATTACHMENT-DELIVERY-ALTERNATIVE-ARCHITECTURE (2026-11-15، محلي غير مُودَع)

**الهدف:** تحقيق معماري شامل عن بدائل آمنة لتسليم مرفقات تيليجرام إلى **نفس** محادثة/مساحة عمل OpenHands. **تحقيق/تصميم فقط — لا تنفيذ.**

**الحُكم الكلي:** **`INVESTIGATION_COMPLETE — NO_SECURE_ALTERNATIVE_FOUND`**. الحاصرات **B1/B2** من Plan 05
أُعيد التحقق منها مقابل المصادر الحالية ولم تُحَلّ. البديل **E** (نطاق مُخفَّض: staging محلي + حالة
محجوبة/يدوية قابلة للتنفيذ) هو الوحيد **`FEASIBLE`** — وهو السلوك الحالي بالفعل.

**أدلّة أولية (2026-11-15، بلا اعتماد/بلا استدعاء إنتاجي):**
- **Cloud V1** v1.92.0 (257 مسارًا): لا رفع/`multipart`/`binary`/`FileContent`؛ مسارات الملفات قراءة فقط؛ `send-message` = نص/صورة فقط.
- **Agent Server** v0.1.0 (40 مسارًا): `POST /api/file/upload/{path}` فقط؛ بلا حصر/حجم/تحقق/ملكية؛ `securitySchemes` فارغ.
- **الكود المصدري** (`software-agent-sdk` @ `2aae48b6…`): `_upload_file` = `is_absolute()`+`mkdir` فقط؛ راوتر واحد بمفتاح واحد `X-Session-API-Key` يشمل `execute_bash_command`+`secrets`؛ الـWebSocket `session` يقبل نص/صورة فقط.
- **الأصل** (`enterprise` @ `7e8551f7…`): `exposed_urls[AGENT_SERVER].url = runtime['url']`؛ `_build_service_url` path/subdomain. **SDK cloud workspace** (`2aae48b6…`): لا allowlist ولا تحقق URL.
- **كوكبوكس رسمية جديدة:** `start-sandbox`, `clone-and-attach`, `warm-sandbox-pool`, `custom-agent-with-tool`, `upload-skills` — توثّق `POST /api/file/upload` بمفتاح كامل الصلاحية على `<sandbox>.prod-runtime.all-hands.dev`.

**البدائل:** A (Cloud upload) = `NOT_FEASIBLE` (لا يوجد). B (Agent Server) = `NOT_FEASIBLE` (B1+B2). C (سطح آخر) = `NOT_FEASIBLE` (نص/صورة فقط). D (وسيط/مزوّد) = `NOT_FEASIBLE` للآلي (لا workflow للمزوّد؛ UI المستخدم ليس آليًا). E = `FEASIBLE`.

**ما لم يُفعَل:** لا تنفيذ، لا كود/مخطّط/جدول/قرار معتمَد تغيّر، لا اعتماد مستخدَم، لا استدعاء إنتاجي. `MINI_APP_ENABLED` وAutopush كما هما.

**الأثر:** `docs/reviews/OHB2-REPAIR-PLAN-06-ATTACHMENT-DELIVERY-ALTERNATIVE-ARCHITECTURE.md` (جديد) + هذا القسم.
**التحقّق:** `git status --short` = الملفان فقط (+ ملف Plan 05 السابق غير المُتتبَّع + تعديل PROGRESS السابق)؛ staged فارغ؛ `.openhands/` لم يُمَس. **لا** commit/push/PR/merge/نشر. **`IMPLEMENTATION NOT AUTHORIZED`.**

## OHB2-PLAN06-INDEPENDENT-REVIEW-FINDINGS-DOCUMENTATION-REMEDIATION (2026-11-14، محلي غير مُودَع)

**الهدف:** معالجة نتائج المراجعة المستقلة العدائية `OHB2-REVIEW-PLAN-06-ATTACHMENT-DELIVERY-ALTERNATIVE-ARCHITECTURE`
(الحُكم `NEEDS_REMEDIATION`) — **تصحيح توثيقي فقط**، بلا أي تغيير في الكود/المخطّط/آلة الحالات/قرارات المالك.

**نتائج المراجعة المُعالَجة:** M-1 (MEDIUM)، L-1 (LOW)، L-2 (LOW)، L-3 (LOW)، I-1 (INFO)، I-2 (INFO).

**التصحيحات (توثيقية فقط):**
- **M-1:** البديل E — إزالة الادّعاء غير المدعوم «البوت يخبر المستخدم كيف يرفع الملف من واجهة OpenHands»
  و«(وهو السلوك الحالي)». الآن مُفصَّل بوضوح: **التخزين المحلي staging مُنفَّذ؛ إرشادات النقل اليدوي غير مُنفَّذة**
  (قرار منتج/UX مستقبلي محتمل). شملت التصحيحات §1، §5، §9، §10، §11.11، §13 P-0، وملخّص قرار المالك.
- **L-1:** §3/§4.2/§14 تُميّز الآن صراحةً بين شكل OpenAPI (`POST /api/file/upload/{path}` → `Success`)،
  وشكل المصدر المُثبَّت (`POST /api/file/upload` بمعامل استعلام `path` → `FileUploadResult`)، وشكل طلب SDK
  (نموذج الاستعلام). الفرق مُبلَّغ كواقع ملاحَظ **بلا تفسير مُختلَق**، وذُكر **عدم تأثيره على B1/B2**.
- **L-2:** §4.3/§14 — **خمس** كوكبوكس؛ **ثلاث** تُظهر الرفع فعليًّا؛ **اثنتان** تُظهران عمليات أخرى.
- **L-3:** §8 تُصنّف **كل** حالة: **3 مُنتَجة** (`pending`, `intent_recorded`, `expired`) و**5 معرَّفة غير مُنتَجة**
  (`rejected` مُشار إليها في مجموعات الحالات النهائية للقراءة لكن لا تُكتب؛ `dispatching`/`uncertain`/`delivered`/`failed` عناصر نائبة).
- **I-1:** §3/§6/§8 — الردّ هو **عدد بايتات** (`FileUploadResult.file_size`) لا «Success only»؛ وحجم مُرجَع **ليس**
  دليلًا على ملكية مساحة العمل أو هوية المحادثة أو التسليم.
- **I-2:** ادّعاء MCP `call-tool` في §5 أصبح **مسنودًا بالمصدر** (`enterprise` @ `7e8551f7…`، `mcp_tool_call_router.py`):
  الخادم يُحمَّل من إعدادات المستدعي المخزَّنة لا من الطلب. §14 يسجّل المصدر.

**ما لم يتغيّر:** نتائج B1/B2، تصنيفات البدائل الخمسة، قرارات D-10/D-11/D-14/D-15/D-16/D-22 المفتوحة، وحالة
`IMPLEMENTATION NOT AUTHORIZED`. **لا** تنفيذ، **لا** إرشادات نقل يدوي في البوت، **لا** تغيير رسائل تيليجرام،
**لا** رفع بعيد، **لا** تغيير `MINI_APP_ENABLED`/Autopush، **لا** commit/push/PR/merge/نشر.

**الأثر:** `docs/reviews/OHB2-REPAIR-PLAN-06-ATTACHMENT-DELIVERY-ALTERNATIVE-ARCHITECTURE.md` (تصحيحات + قسم §17)
+ هذا القسم (إضافة فقط). تقرير Plan 05 لم يُمَس؛ `.openhands/` لم يُمَس.

**الحالة:** **DONE — READY FOR INDEPENDENT REVIEW** (توثيق فقط). **مطلوب مراجعة مستقلة جديدة** تفحص الـdiff الناتج.

## OHB2-PLAN07-A-SECURE-PULL-FEASIBILITY-INVESTIGATION (2026-11-14، محلي غير مُودَع)

**الهدف:** تحقيق جدوى أمني مُسنَد للمستودع لـ **Plan 07-A — Secure Pull** (تسليم مرفقات بالسحب:
البوت يخزّن الملف محليًّا ← يعرض رابط HTTPS مؤقّت ضيّق النطاق ← يرسل تعليمة للمحادثة القائمة ←
الوكيل ينزّل الملف في مساحة العمل الصحيحة ← تحقّق بالحجم وSHA-256). **تحقيق فقط — لا تنفيذ.**

**الحُكم:** **`FEASIBLE WITH BLOCKERS — DESIGN ONLY AFTER SPECIFIED BLOCKERS`**. النصف «الخدْمي»
ممكن بإعادة استخدام مكوّنات قائمة، لكن النصف «إثبات التسليم» **محجوب** بقرارات مالك غير محسومة.

**حقائق مُتحقَّقة (من الكود/المصدر المُثبَّت/الإعداد هذه الجلسة):**
- سيرفر ASGI يعمل داخل **نفس العملية** (Uvicorn task) — `bot/web/runner.py` + `bot/app.py::_wire_mini_app`؛
  نفس مالك SQLite ونفس `OpenHandsClient` (`docs/MINI_APP.md` §1). **مفيش** worker/عملية/مالك جديد.
- staging: جذر `0700` fail-closed + كتابة `O_CREAT|O_EXCL|O_NOFOLLOW` + حصر بالجذر + توكنات عشوائية
  غير شفّافة (`bot/attachments.py:200–265,587,1323`). حالات الدفعة: 3 مُنتَجة فقط
  (`pending`/`intent_recorded`/`expired`)؛ `dispatching`/`uncertain`/`delivered`/`failed`/`rejected`
  **معرَّفة ولا تُكتب** ⇒ آلة التسليم البعيد **غير مُنفَّذة**.
- تسليم لِلمحادثة القائمة عبر `POST /app-conversations/{id}/send-message` بمفتاح `OPENHANDS_API_KEY`
  الموجود (`bot/openhands_client.py:337`). البوت **لا يملك** `session_api_key` ولا ينفّذ أوامر في الساندبوكس.
- الأصل العام HTTPS حقيقي على **هذا الـ runtime** (Traefik + Let's Encrypt، من `docs/OHB2_HOSTING_DECISION.md` §1.2–1.3)؛
  لكن مستضيف الإنتاج الموثّق (Katabump) = **long polling بلا منفذ وارد** ⇒ لا يستضيف نقطة السحب.
- أنماط قابلة لإعادة الاستخدام: توكن عشوائي + SHA-256 عند التخزين (`bot/web/sessions.py`)،
  محدّد معدّل (`bot/web/ratelimit.py`)، رد مرفق آمن (`_attachment`, `bot/web/app.py:95–108`).

**حاصرات/غير مُتحقَّق:** **D-06** (جذر مساحة العمل الموثوق) و**D-02/D-03** (دليل تسليم موثوق غير
صادر عن الوكيل) **حاجزان ومفتوحان**؛ **قدرة الساندبوكس على الاتصال الخارجي HTTPS** و**توفّر أداة
Terminal** غير مُتحقَّقتين ([U]) — لا نستنتج الاتصال من مجرّد وجود Terminal؛ **الأصل العام مستقر؟**
غير مُتحقَّق (ephemeral)؛ **تجزئة التوكن عند التخزين** تتطلّب تغيير مخطّط (خارج النطاق).

**آلة الجدوى:** PASS (F1–F3,F5,F6,F11,F14,F17) · FAIL (F4,F8,F15) · BLOCKED (F12,F13) · UNVERIFIED (F7,F9,F10,F16).
**تجربة مضبوطة:** **لم تُجرَ** — لا يوجد بيئة معزولة آمنة قائمة؛ خطة اختبار قابلة للتكرار موصوفة
في التقرير §9 وتبقى UNVERIFIED.

**البديل لا يضعف استنتاجات Plan 05/06:** يتحاشى B1/B2 **بقلب اتجاه الشبكة** (الوكيل يسحب)، لكنه
**يرث** حاصرات الإثبات/الهوية (D-06/D-02/D-03) ويُضيف سطحًا جديدًا (تسرّب توكن عبر URL/proxy/referer).

**ما لم يُفعَل:** لا تنفيذ، لا نقطة تنزيل عامة، لا كشف لمجلد الـ staging، لا تغيير كود/مخطّط/قرار معتمَد،
لا تغيير آلة الحالات/outbox/worker/polling، لا استدعاء إنتاجي/اعتماد/ملف مستخدم حقيقي، لا نشر/DNS/TLS.
Plan 07-B (تصميم) وPlan 07-C (تنفيذ) **لم يُنفَّذا وليسا مُصرَّحًا بهما**. `MINI_APP_ENABLED`/Autopush كما هما.
**لا** commit/push/PR/merge/نشر.

**الأثر:** `docs/reviews/OHB2-PLAN-07-A-SECURE-PULL-FEASIBILITY-INVESTIGATION.md` (جديد) + هذا القسم (إضافة فقط).
تقريرا Plan 05 (`sha256 4944714a…`) وPlan 06 (`sha256 4450b77c…`) **لم يُمَسّا**. `.openhands/` لم يُمَس.

**الحالة:** **DONE — INVESTIGATION COMPLETE** (جدوى فقط). **مطلوب مراجعة مستقلة** + قرار مالك على D-06/D-02/D-03.

## OHB2-PLAN07-A2-DELIVERY-IDENTITY-AND-EVIDENCE-RESOLUTION (2026-11-14، محلي غير مُودَع)

**الهدف:** تحقيق مُسنَد للمستودع لحسم حاصرات Plan 07-A: **D-06** (جذر مساحة العمل الموثوق)،
**D-02/D-03** (دليل تسليم مستقل وموثوق)، **F4** (تخزين توكن آمن). **تحقيق فقط — لا تنفيذ.**

**الحُكم النهائي:** **`BLOCKED — OWNER ARCHITECTURAL DECISION REQUIRED`**. لا يجوز بدء تصميم Plan 07-B
الكامل؛ قد يُسمح بتصميم **محدود best-effort** فقط بموافقة مالك صريحة تفيد بأن التسليم **غير مُتحقَّق**.

**D-06 — قراءة جذر مساحة العمل موجودة وتشحن، لكن الربط ناقص:**
- **[F]** `GET /api/v1/app-conversations[/search]` يرجّع `AppConversation.repositories[]` →
  `ConversationRepository.path` = «Absolute path of the folder in the sandbox» (كاش Cloud spec v1.92.0،
  257 مسارًا؛ `readOnly`، تحت `APIKeyHeader`). المصدر: وسم `archiveworkspacepath` **مكتوب من الخادم**
  (مفتاح محجوز) — لا يستطيع العميل ضبطه.
- **[F]** agent-server يحسب جذره على المسار المقيَّد: `bind_local_conversation_runtime` →
  `resolve().is_relative_to(workspace_root)` (وإلا 422) — لكن يتطلّب مفتاحًا كامل الصلاحية
  (`X-Session-API-Key`) ⇒ حاجز B1 من Plan 05.
- **[F]** الناقص: **ربط U-12** بالثلاثي `(principal, conversation_id, operation_id)` + تفويض الكتابة
  (جديد/UNVERIFIED). تحت التجميع، الشقيق يتشارك القاعدة (`grouped_workspace_dir`، `oh_remote.py:1021`).
- **[F]** البوت **لا يخزّن** جذر مساحة عمل/`sandbox_id`/runtime URL (يقرأ `sandbox_id` عابرًا للاستئناف فقط).
- **مصفوفة:** قراءة Cloud = RESOLVABLE WITH EXISTING PROVIDER EVIDENCE؛ الربط U-12 = NEW PROVIDER
  CAPABILITY؛ best-effort = OWNER-APPROVED ARCHITECTURAL CHANGE؛ fail-closed = NOT RESOLVABLE.

**D-02/D-03 — لا يوجد دليل تسليم مستقل اليوم:**
- **[F]** لا بدائية تُثبت قراءة محتوى **كاملة** (F6b)؛ `delivered` غير قابل للوصول؛ يلزم U-3 من مُصدِر
  **غير وكيلي** (D-03) من مصدر **مُهدَّأ** (D-04) — كلها غير موجودة.
- **[F] أقوى بدائية قائمة:** `GET /api/v1/app-conversations/{id}/file` (قراءة ملف بمسار مساحة العمل،
  user-scoped، يمرّ بترحيل runtime من جانب الخادم) — والبوت **يستخدمها بالفعل** (`bot/openhands_client.py`).
  لكنها **ليست دليلًا**: ترجّع محتوى لا حجمًا/هاشًا، وكيل، ولا تربط النتيجة بالعملية ⇒ تُضيّق الفجوة ولا
  تُغلقها.
- **الحُكم:** D-02/D-03 غير قابلين للتحقّق المستقل اليوم ⇒ BLOCKED.

**F4 — لا يوجد حقل متوافق ولا سرّ ثابت:**
- **[F]** `attachment_items.staging_token` = اسم ملف خام (ليس هاش)؛ `web_sessions.token_hash` جدول منفصل
  لجلسات الـ Mini App. لا يوجد app/signing/HMAC secret في `bot/config.py`.
- **التوصية (least-invasive):** **الخيار C** — جدول جديد يخزّن **هاش SHA-256** لتوكن `secrets.token_urlsafe`
  256-بت (نمط `bot/web/sessions.py`)، TTL ≤ 15 دقيقة، حذف=إبطال. بديل مفضّل إن قُبِل: **E** (بلا bearer URL).
  **يتطلّب تغيير مخطّط + موافقة مالك** (غير مُصرَّح به هنا).

**البدائل:** (1) best-effort فقط · (2) مُتحقَّق عبر U-12/U-3 (يشترط قدرة جديدة) · (3) مساحة عمل مشتركة
معتمَدة · (4) بلا ادّعاء تحقّق (تخفيض صريح، ليس مكافئًا) · (5) التخلّي.

**قرارات المالك المفتوحة (لم تُحسم):** D-02, D-03, D-04, D-06, D-10, D-11, D-14, D-22 (حاجزة)؛
D-12, D-15, D-16, D-24 (تأكيد). جديدة: قبول best-effort مقابل إلزام U-12/U-3؛ اعتماد تغيير مخطّط F4؛
اعتماد أصل عام مستقر.

**الحد الأدنى من قدرات المزوّد:** U-12 (ربط الجذر) + U-3 (إقرار قراءة موثوق) + D-04 (مصدر مُهدَّأ) +
اعتماد مقيَّد النطاق (أو مسار Cloud مفوَّض) + أصل عام مستقر.

**ما لم يُفعَل:** لا تغيير كود/مخطّط/ترحيل/إعداد/مسار؛ لا جدول/عمود/فهرس/مخزن توكن/انتقال حالة؛
لا عامل/مجدول/عملية/خدمة/مالك SQLite جديد؛ لا نقطة تنزيل/رابط عام؛ لا استدعاء إنتاجي/اعتماد/ملف مستخدم؛
لا تغيير محادثة/مساحة عمل/ساندبوكس. Plan 07-B/07-C **لم يُنفَّذا وليسا مُصرَّحًا بهما**.
**لا** commit/push/PR/merge/نشر/Autopush. `MINI_APP_ENABLED` كما هو.

**الأثر:** `docs/reviews/OHB2-PLAN-07-A2-DELIVERY-IDENTITY-AND-EVIDENCE-RESOLUTION.md` (جديد) + هذا القسم
(إضافة فقط). تقارير Plan 05 (`4944714a…`) وPlan 06 (`4450b77c…`) وPlan 07-A (`8faec96b…`) **لم تُمَس**.
`.openhands/` لم يُمَس. **تسليم المرفقات يبقى NOT IMPLEMENTED.** **مطلوب مراجعة مستقلة.**

## OHB2-PLAN08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN (2026-11-14، محلي غير مُودَع)

**النوع:** تحقيق + تصميم UX/منتج/تقني فقط — **بلا تنفيذ**.
**الحُكم النهائي:** **`DESIGN READY WITH IMPLEMENTATION PREREQUISITES`**.
يوجد مسار تنفيذ يدوي **آمن ومحدود** (بلا نقطة/رابط عام/توكن/مخطّط/عامل جديد)، لكن **لا يوجد مسار
استرجاع قائم للمستخدم اليوم** ⇒ يلزم تنفيذ محدود + قرار مالك على النطاق.

**Baseline:** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f4…`؛ divergence `0 0`. staged: لا شيء.
`MINI_APP_ENABLED=False` (افتراضي)؛ Autopush غير مُشغَّل؛ `concurrent_updates(True)` كما هو.
حِفظ الأصول القائمة: 4 تقارير untracked + `.agent/PROGRESS.md` (إضافة فقط).

**تقرير Plan 05/06/07-A/07-A2 (تحقّق بايت-بايت قبل الكتابة):**
Plan 05 `4944714a…` (428) · Plan 06 `4450b77c…` (617) · Plan 07-A `8faec96b…` (509) ·
Plan 07-A2 `8aa583d2…` (451) — **كلها لم تُمَس**.

**Investigation A — دورة حياة المرفق (مُتحقَّق من المصدر):**
- البايتات: `<db_dir>/attachment_staging/` (0700/0600)، اسم = توكن عشوائي `secrets.token_hex(16)`
  (`attachments.py:108–111,199–201,204–210,585–594`). المالك الوحيد = SQLite واحد
  (`attachment_batches/items/message_identity`, `db.py:770–815`).
- الهوية: `attachment_message_identity(telegram_id,chat_id,message_id,batch_id,conversation_id)`
  PK مركّب + FK RESTRICT (`db.py:804`). **`file_id` غير مخزَّن** (البايتات هي النسخة الوحيدة).
- الحالات **المكتوبة فعلًا:** `pending` (`attachments.py:704`)، `intent_recorded` (`db.py:1630`)،
  `expired` (`attachments.py:869,1128`). **غير مكتوبة:** `dispatching/uncertain/delivered/rejected/
  failed` ⇒ **`delivered` غير قابل للوصول** (لا تسليم بعيد).
- حالات العنصر: `pending→stored` (CAS ذرّي `db.py:1224`) `→reaped` (`db.py:1463`).
- الانتهاء/الكنس: مهلة ثابتة **15 دقيقة**؛ المراقب القائم يشغّل `OpportunisticSweeper` (≥60 ث)
  (`attachments.py:1376–1432`، `bot/app.py:227–241`)؛ الكنس DB-أولًا مع حُرّاس صارمة
  (توكن مقطع آمن + `_is_within` + `lstat` + ملف عادي؛ symlink⇒`unsafe` بلا حذف).
- الاسم/النوع: `display_name` **وصفي فقط** (لا يُستخدم كمسار)؛ **MIME غير مخزَّن**.
- **لا يوجد أي مسار قراءة للبايتات المخزّنة إلى المستخدم** (grep على `bot/` بلا نتيجة) ⇒ لا استرجاع،
  ولا تغيير حالة بالاسترجاع، ولا استرجاع متكرّر اليوم.

**Investigation B — خيارات الاسترجاع اليدوي:**
- **B1 (البوت يعيد إرسال الملف): `REQUIRES IMPLEMENTATION`.** `send_document` موجود
  (`handlers.py:1460,1559`؛ `sender.py:31,71`) وسقف Bot API = 50 MiB (`sender.py:19`) > سقف الوارد
  20 MB ⇒ لا تعارض. لكن outbox **نصّي فقط** (`db.py:179–180`) ⇒ يلزم نوع عنصر مستند ⇒ **D-22**.
  **بلا عامل جديد** (يركب على tick الـ outbox القائم).
- **B2 (تنزيل من الـ Mini App): `REQUIRES IMPLEMENTATION`.** يوجد مسار مصادَق `_attachment`
  (`app.py:95–108`) وتنزيل Blob نفس-الأصل (`app.js:1046–1055`)، لكن **لا مسار يخدم البايتات
  المخزّنة**؛ ويجب مسار كوكي جديد يعيد استخدام `_guarded`+الملكية. **بلا رابط bearer عام.**
  سلوك تنزيل Blob في WebView أندرويد تيليجرام **UNVERIFIED** (مُختبَر في DOM stub فقط).
- **B3 (أي مسار قائم آخر): `NOT FEASIBLE`** (لا مسار يُرجع البايتات المخزّنة).
- **التوصية:** B1 أولًا (أكثر موثوقية داخل تيليجرام)، وB2 لاحقًا اختياريًّا.

**Investigation C/D/E:**
- رحلة يدوية 7 خطوات تفصل صراحةً: تخزين محلي ≠ استرجاع ≠ رفع يدوي ≠ تسليم بعيد مُتحقَّق.
- نصوص عربية مقترحة (§6): استلام/جاهز للتنزيل/منتهي/فشل تنزيل/تعليمات نقل/تنبيه «مايقدرش يتأكّد».
- تحليل أمني: معظم المخاطر **مُخفَّفة فعلًا** (ملكية، توكن-فقط، `O_NOFOLLOW`, `_is_within`,
  allowlist امتداد/magic)؛ **غير مُخفَّف:** سباق استرجاع↔كنس (لا استرجاع بعد)، ازدواج إرسال B1،
  والالتباس «محلي مقابل بعيد» (فجوة الـ UX الأساسية). **لا تخفيض أمني.**
- الحدود المعمارية محفوظة: عملية واحدة، مالك SQLite واحد، بلا عامل/مجدول/خدمة جديدة، بلا تغيير
  polling/إقرار/`concurrent_updates`، `MINI_APP_ENABLED` معطّل، Autopush معطّل.

**قرارات المالك المفتوحة:** D-22 (نوع outbox مستند)، D-12 (ثلاثي الأحجام)، D-15 (نافذة 15 دقيقة)،
D-16 (idempotency)، النطاق (B1 فقط مقابل B1+B2)، صياغة §6. **U-12/U-3/D-04/D-06/D-02/D-03 تبقى
الهدف بعيد المدى ولا تُستبدَل.**

**ما لم يُفعَل:** لا كود/واجهة/مخطّط/ترحيل/إعداد/تبعيات/نشر؛ لا نقطة/رابط/توكن جديد؛ لا تنفيذ Plan 08؛
لا Plan 07-B/07-C. **لا** commit/push/PR/merge/نشر/Autopush. الأثر:
`docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md` (جديد) + هذا القسم (إضافة فقط).
**مطلوب مراجعة مستقلة.**

## OHB2-REVIEW-PLAN08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN (2026-11-15، مراجعة مستقلة عدائية، قراءة فقط)

**النوع:** مراجعة مستقلة عدائية، قراءة فقط. **الحُكم: `NEEDS_REMEDIATION`** (لا يُصرّح بالتنفيذ).
**التقرير المستهدف:** `docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md`
(sha256 `18b29203…`، 419 سطر) — **لم يُمَس**.

**Baseline (مُتحقَّق مستقلًّا، لا من التقرير):** branch `main`؛ HEAD=`main`=`origin/main`=
`facf1f42…`؛ divergence `0 0`؛ staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: 5 تقارير
(05/06/07-A/07-A2/08)؛ ignored: `.openhands/` (لم يُمَس). `MINI_APP_ENABLED=False`؛ Autopush غير
مُشغَّل؛ `concurrent_updates(True)` كما هو. إعادة حساب الهاشات طابقت: 05 `4944714a…` (428) ·
06 `4450b77c…` (617) · 07-A `8faec96b…` (509) · 07-A2 `8aa583d2…` (451).

**تحقّق دورة الحياة (كله صحيح):** الجذر `attachment_staging` 0700/0600 (`attachments.py:204–210`)،
توكن `token_hex(16)` (`:199–201`)، مالك SQLite واحد + `foreign_keys=ON` fail-closed
(`db.py:560–565`)، `attachment_message_identity` PK مركّب + FK RESTRICT (`db.py:804–813`)،
`file_id` غير مخزَّن، الحالات المكتوبة فعلًا `pending`/`intent_recorded`/`expired` فقط
(`attachments.py:704`، `db.py:1630`، `attachments.py:869,1128`) و`delivered` غير قابل للوصول،
`pending→stored→reaped`، TTL 15 دقيقة، الكنس DB-أولًا مع حُرّاس صارمة، **لا مسار قراءة للبايتات
المخزّنة إلى المستخدم** (grep شامل بلا نتيجة).

**تحليل B1/outbox:** الـ outbox **نصّي فقط** — المخطّط `(id, conversation_id, chat_id, text,
status, …)` بلا عمود payload/kind (`db.py:608–621`) والإرسال `client.send_message(...)` لـ
**OpenHands** (`openhands_client.py:337`) لا لتيليجرام. B1 يحتاج **نوع عملية متين جديد** و/أو حالة
دورة حياة جديدة ⇒ **D-22 (حاجز مالك)**. أدوات at-most-once موجودة (`pending→claimed→sending→
sent|unknown`، `outbox.py:298–470`) لكن **لا تُطبَّق تلقائيًّا** على إرسال مستند جديد. الفصل السُّبعي
للأحداث (تخزين محلي ≠ تسجيل outbox ≠ قبول Telegram ≠ تسليم للمستخدم ≠ تنزيل المستخدم ≠ رفع المستخدم
≠ تسليم بعيد مُتحقَّق) صحيح.

**B2:** لا مسار قائم يخدم البايتات المخزّنة؛ ممكن مسار كوكي يعيد استخدام `_guarded`+`_attachment`
بلا رابط عام؛ `_attachment` يقرأ كاملًا في الذاكرة وبلا `Range`؛ **تنزيل WebView الحقيقي غير
مُتحقَّق** (اختبار DOM stub فقط).

**النتائج:** HIGH — **F-01** حدّ «20 MB» غير مُتحقَّق ويُقدَّم كحقيقة (الحدّ المفروض فعلًا هو
`MAX_ATTACHMENT_BYTES=3 MiB`؛ لا ثابت 20 MB في المستودع)؛ **F-04** تعارض تسمية غير مُفصَّح بين
B1/B2/B3 في Plan 08 و**Stage B1/B2/B3** في السجل/الخطة المرحلية (`NOT AUTHORIZED TO START`)؛
**S-13** لا رسالة حالية تفرّق بين «محلي» و«بعيد» (`ATTACHMENT_ACCEPTED_TEXT`، `handlers.py:1601`).
MEDIUM — **F-02** التقرير يقلّل من شرط B1 المعماري (D-22)؛ **F-03** توصية B1 مُدّعاة لا مُستنتَجة
(مقايضة B1/B2 غير مُنمذَجة). LOW/INFO — F-05 دقّة اقتباسات، F-06 دمج الشدّة/الحالة، F-07 زر غير موجود.

**الاختبارات (مُعاد تشغيلها مستقلًّا):** 245 passed (مرفقات)؛ 301 passed (outbox+repair02)؛
**3060 passed / 0 failed** (كامل، بعد تثبيت التبعيات نظاميًّا كما يفعل CI)؛ pyflakes **0**؛
Node **250 pass / 0 fail**. الفشل الوحيد الأول (`test_deploy_manifest`) كان **بيئيًّا** (تثبيت في
user-site + `HOME` مؤقّت في الاختبار) لا انحدارًا — زال بعد التثبيت النظامي. لا نداءات إنتاج/أسرار/
مرفقات حقيقية.

**ما لم يُفعَل:** لا كود/واجهة/اختبار/مخطّط/ترحيل/إعداد/تبعيات عُدِّلت؛ لا تنفيذ B1/B2؛ لا Plan 07-B/C.
الأثر: `docs/reviews/OHB2-REVIEW-PLAN08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md` (جديد) + هذا القسم
(إضافة فقط). **لا** commit/push/PR/merge/نشر/Autopush. تقارير 05/06/07-A/07-A2/08 بايت-بايت دون تغيير.
**المطلوب من المالك:** حسم **D-22** + اعتماد النطاق (B1/B2) + اعتماد صياغة §6، وإصلاح بنود §12.

## OHB2-REMEDIATE-PLAN08-MANUAL-ATTACHMENT-TRANSFER-DESIGN (2026-11-15، إصلاح تصميم فقط — لا تنفيذ)

**النوع:** إصلاح وثيقة تصميم (توثيق فقط). **الحُكم: `REMEDIATION COMPLETE WITH OPEN OWNER DECISIONS`.**
**الهدف:** `docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md` (أُصلِح في مكانه،
419→812 سطر). **المراجعة المستقلة** `docs/reviews/OHB2-REVIEW-PLAN08-…md` **لم تُمَس** (sha256
`71cc88c8…`).

**Baseline (مُتحقَّق):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: 6 تقارير؛ ignored: `.openhands/`،
`.pytest_cache/` (لم تُمَس). `MINI_APP_ENABLED=False`؛ Autopush غير مُشغَّل؛ `concurrent_updates(True)`
كما هو. هاشات 05/06/07-A/07-A2 دون تغيير؛ Plan 08 قبل الإصلاح `18b29203…`.

**إعادة التحقق من كل نتيجة قبل التعديل (كلها مؤكَّدة):**
- **F-01:** لا ثابت 20 MB في `bot/`؛ السقف المفروض `MAX_ATTACHMENT_BYTES=3 MiB` (`attachments.py:99`)
  مطبَّق على كل مرفق (`handlers.py:1878`). الحصص الإضافية (`MAX_ITEMS_PER_BATCH=10`،
  `MAX_STAGING_TOTAL_BYTES=64 MiB`) **معطّلة افتراضيًّا** (D-12). سقف الرفع الصادر 50 MiB (`sender.py:19`).
- **F-02:** outbox **نصّي فقط** — المخطّط بلا عمود payload/kind (`db.py:608–621`)؛ يرسل لـ OpenHands
  (`openhands_client.py:337`). MT-1 يحتاج عملية مستند متينة جديدة ⇒ **D-22 (حاجز مالك)**.
- **F-03:** لا مقارنة سابقة؛ بُنيت مصفوفة MT-1/MT-2/MT-3 + جدول مقايضة؛ **سُحِبت توصية B1-first**.
- **F-04:** تعارض تسمية مؤكَّد (register `:710`/`:1236` + staged plan `:739`/`:756`/`:768` = مراحل
  بعيدة `NOT AUTHORIZED`)؛ استُبدِلت بـ **MT-1/MT-2/MT-3** + قاموس مصطلحات (§9).
- **S-7:** لا مسار استرجاع؛ الكنس DB-أولًا (`attachments.py:1020`/`:1316`/`:1334`) ⇒ §13 تحليل 9 حالات
  (مستقبلية، مقترحات فقط).
- **S-8:** CAS/`unknown` at-most-once (`outbox.py:447–470`)؛ لا مفتاح idempotency لتيليجرام ⇒ §14 مصفوفة
  12 حالة؛ **لا ادّعاء exactly-once**.
- **S-13:** `ATTACHMENT_ACCEPTED_TEXT` (`handlers.py:1601`) بلا تمييز محلي/بعيد ⇒ §10 صياغة عربية كاملة
  + تسميات حالة مفاهيمية.
- **LOW/INFO:** F-05 اقتباسات مضبوطة (`db.py:804–813`)؛ F-06 فصل الشدّة/الحالة (§11)؛ F-07 الأزرار
  المقترحة موسومة PROPOSED (§10.2/§19)؛ §18 مصفوفة تتبّع لكل النتائج.

**بنية الوثيقة المُصلَحة:** 22 قسمًا مطابقًا للمطلوب (Task ID/verdict → حدّ التفويض → Baseline →
دورة الحياة → حدود الحجم → عقد outbox → مقارنة MT → توصية → قاموس → صياغة عربية → نموذج حالة → تهديدات
→ سباق التنظيف → ازدواج الإرسال → مراحل مقترحة → معايير قبول → قرارات المالك → مصفوفة الإصلاح →
الواجهة الحالية/المقترحة → الاختبارات → تغييرات/Git → القرار التالي).

**التحقّق (قراءة فقط، توثيقي):** لا تشغيل لاختبارات وقت تشغيل (غير مطلوب/غير مُدّعى). فحوص: عدد الأسوار
متوازن (22)؛ لا ادّعاء «20 MB» إلا في نص السحب؛ لا تسميات B1/B2/B3 كخيارات يدوية (فقط مراحل بعيدة
مُفصَّلة)؛ الاستشهادات مضبوطة ضد المصدر؛ 0 ملفات كود/واجهة/اختبار/مخطّط/إعداد/تبعيات معدَّلة.

**الملفات:** `docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md` (إصلاح في مكانه) +
هذا القسم (إضافة فقط). **لم يتغيّر:** تقرير المراجعة المستقلة + 05/06/07-A/07-A2 (هاشات §3.2) +
`.openhands/`. **لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged.
**القرار المطلوب من المالك:** حسم **D-22** + اختيار النطاق (MT-1/MT-2/لا شيء) + اعتماد صياغة §10.
**لا تنفيذ لأي خيار قبل ذلك.** Plan 07-B/07-C لا يزالان غير مُصرَّح بهما.

## OHB2-REVIEW-PLAN08-DESIGN-REMEDIATION (2026-11-15، مراجعة مستقلة ثانية، قراءة فقط)

**النوع:** مراجعة عدائية مستقلة ثانية (قراءة فقط). **الحُكم: `PASS_WITH_NOTES`.** لا تُصرّح بأي تنفيذ
ولا تحسم أي قرار مالك. **الهدف:** `docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md`
(sha256 `0914609f…`، 812 سطر) مقابل المراجعة المستقلة الأصلية `71cc88c8…` (406 سطر، لم تُمَس).

**Baseline (مُتحقَّق مستقلًّا):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: **6** تقارير؛ ignored: `.openhands/`
(mtime `2026-11-14 16:27`، لم تُمَس)، `.pytest_cache/`. `MINI_APP_ENABLED=False`؛ `concurrent_updates(True)`
كما هو؛ Autopush غير مُشغَّل. هاشات 05 `4944714a…` · 06 `4450b77c…` · 07-A `8faec96b…` · 07-A2 `8aa583d2…`
(دون تغيير).

**النتائج:** كل نتائج المراجعة الأولى **مُغلَقة** مقابل المصدر الحالي:
- **F-01 CLOSED:** سُحِب ادّعاء «20 MB»؛ السقف المفروض 3 MiB (`attachments.py:99`)؛ لا `20 MB` في `bot/`؛
  حد تيليجرام للتنزيل مُوسَم `[U]`؛ 50 MiB سقف رفع صادر (`sender.py:19`).
- **F-02 CLOSED:** عقد outbox نصّي بلا payload/kind (`db.py:608–621`)؛ يرسل لـ OpenHands
  (`openhands_client.py:337`)؛ MT-1 محجوب بـ D-22 (غير محسوم، حاجز).
- **F-03 CLOSED:** مصفوفة §7.4 مصدرية؛ جدول مقايضة §8؛ سُحِبت توصية B1-first؛ لا فائز مُعلَن.
- **F-04 CLOSED:** تسميات MT-1/MT-2/MT-3 + قاموس §9؛ مراحل Stage B1/B2/B3 البعيدة منفصلة و`NOT AUTHORIZED`.
- **F-05/F-06/F-07 CLOSED:** اقتباسات مضبوطة (`db.py:804–813`)؛ فصل الشدّة/الحالة (§11)؛ الأزرار
  المقترحة موسومة PROPOSED (§10.2/§19).
- **S-7 CLOSED** (§13، 9 حالات، كلها مستقبلية غير قابلة للوصول اليوم، «الأذونات لا تحلّ السباق»)؛
  **S-8 CLOSED** (§14، 12 حالة، لا exactly-once، لا مفتاح idempotency مُفترَض)؛ **S-13 CLOSED**
  (§10، 8 مقاطع + تسميات مفاهيمية ليست حالات قاعدة بيانات).

**ملاحظات متبقّية (غير حاجزة):** **R-1 LOW** §3.1 «five untracked reports» قديم (6 الآن)؛
**R-2 LOW** §20 «3 call sites» عدّ ناقص (4 نداءات `send_document`)؛ **R-3 INFO** مدى `outbox.py:447–470`
لـ CancelledError (الفعل `472–478`)؛ **R-4 INFO** وسم «F-08» بلا نظير في المراجعة الأولى.

**الاختبارات (نُفِّذت هنا):** attachment subset **245 passed** (exit 0)؛ `-k "outbox or repair_plan_02"`
**301 passed/2759 deselected**؛ **full suite 3060 passed**؛ `pyflakes` **0**؛ `node --test` **250 pass/0 fail**.

**الملفات:** أُنشئ `docs/reviews/OHB2-REVIEW-PLAN08-DESIGN-REMEDIATION.md` + هذا القسم (إضافة فقط).
**لم يتغيّر:** Plan 08 المُصحَّح + المراجعة الأصلية + 05/06/07-A/07-A2 (هاشات §3) + `.openhands/`.
**لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged؛ **لا تنفيذ لأي خيار.**
**القرار المطلوب من المالك:** حسم **D-22** + اختيار النطاق (MT-1/MT-2/لا شيء) + اعتماد صياغة §10؛
MT-2 ليس خاليًا من القرارات (نطاق + تحقّق WebView).

## OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER (2026-11-15، تحضير قرار مالك — توثيق فقط)

**النوع:** تحضير قرار مالك (توثيق فقط). **لم يُتَّخذ أي قرار، ولم يُعتمَد أي خيار، ولا تنفيذ.**
**الملف الجديد:** `docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md`
(18 قسمًا، إنجليزي، الحالة `PROPOSED — OWNER DECISION REQUIRED`).

**Baseline (مُتحقَّق):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: 7 تقارير؛ ignored: `.openhands/`
(mtime `2026-11-14 16:27`، لم تُمَس)، `.pytest_cache/`. `MINI_APP_ENABLED=False`؛ Autopush غير مُشغَّل.

**محتوى القرار:** يعرض MT-1 (إرجاع عبر تيليجرام) وMT-2 (تنزيل من الـ Mini App) والتأجيل بأدلّة من
المصدر الحالي، ويرفع قرارات المالك (خصوصًا D-22) دون حسمها. مصفوفة §8 متوافقة مع §4/§5/§7؛ لا فائز
مُعلَن («NO OPTION IS SELECTED…»). §14 ورقة قرار مستقلة A–F بلا أي انحياز.

**تحقّق المصدر (مُعاد):** `MAX_ATTACHMENT_BYTES=3 MiB` (`attachments.py:99`)؛ staging `0700`/`0600`
وتوكن شفّاف (`:108–111`,`:199`)؛ TTL 15 دقيقة (`db.py:261`)؛ outbox نصّي بلا payload/kind
(`db.py:608–621`) ويرسل لـ OpenHands (`openhands_client.py:337`)؛ `send_document` 4 نداءات داخل الذاكرة
(`handlers.py:1460`,`:1559`؛ `sender.py:31`,`:76`)؛ لا مسار يقرأ `attachment_staging`؛ لا `Range/206`؛
حالات الدفعة المكتوبة فعليًّا `pending`/`intent_recorded`/`expired` فقط. D-22/D-12/D-15/D-16 منقولة من
السجل بدقّة (`:1042–1060`، `:158`، `:161`، `:162`).

**التحقّق (توثيقي):** كل المراجع داخل المدى؛ لا آثار heredoc؛ أسوار/جداول متوازنة (0 مشاكل)؛ لا روابط
داخلية؛ لا درجات رقمية/تقديرات؛ الصياغة العربية §11 محفوظة كـ PROPOSED.

**الملفات:** أُنشئ ملف القرار + هذا القسم (إضافة فقط). **لم يتغيّر:** Plan 08 المُصحَّح `0914609f…`،
المراجعتان `71cc88c8…`/`af943437…`، 05/06/07-A/07-A2، أي سجل قرارات قائم، أي كود/اختبار/مخطّط/إعداد،
`.openhands/`. **لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged؛ **لا اختيار لأي خيار ولا تنفيذ.**

## OHB2-PLAN09-MT2-AUTHENTICATED-MINI-APP-ATTACHMENT-DOWNLOAD-DESIGN (2026-11-15، تصميم/جدوى فقط)

**النوع:** استقصاء معماري + تحليل أمني + تصميم مقترح فقط. **لا تنفيذ، ولا تغيير سلوك وقت تشغيل.**
**الملف الجديد:** `docs/reviews/OHB2-PLAN09-MT2-AUTHENTICATED-MINI-APP-ATTACHMENT-DOWNLOAD-DESIGN.md`
(25 قسمًا). **الحُكم:** `FEASIBLE WITH BLOCKERS — OWNER DECISIONS REQUIRED`.
**الاتجاه المُختار من المالك:** MT-2 (تنزيل من الـ Mini App) — **للتصميم فقط** (ورقة القرار A2)،
**ليس تصريح تنفيذ**.

**Baseline (مُتحقَّق):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: 8 ملفات (منها ملف القرار)؛ ignored:
`.openhands/` (mtime `2026-11-14 16:27`، لم تُمَس)، `.pytest_cache/`. `MINI_APP_ENABLED=False`؛
`concurrent_updates(True)` كما هو؛ Autopush غير مُشغَّل.

**النتائج الأساسية (مُتحقَّقة من المصدر):** يمكن تصميم MT-2 بأمان فوق المعمارية الحالية بلا مالك
SQLite ثانٍ/عملية/عامل/مجدول/مخطط/تغيير تخزين توكن: إعادة استخدام `_guarded`
(`web/app.py:432`)، جلسات `web_sessions` (هاش فقط، كوكي `HttpOnly/Secure/SameSite=Strict`)،
تفويض الملكية (`files.py:220`)، هوية المرفق (عنصر→دفعة→`telegram_id`+`conversation_id`،
`db.py:769–792`)، و`StreamingResponse` (starlette 1.3.1، متاح). لا مسار يقرأ `attachment_staging`
اليوم؛ لا `Range/206`. **الحواجز:** تحقّق WebView على أندرويد 12 حقيقي `UNVERIFIED` (خطة §13)؛
سباق الكنس/الاسترجاع يحتاج ثابتًا أدنى (§11)؛ قرارات النطاق والصياغة مفتوحة. **D-22 و D-16 غير
منطبقين على MT-2** (D-22 خاص بالـ outbox؛ MT-2 GET idempotent)؛ **D-15** يجب تأكيده؛ **D-12** يخص
الصياغة/الحدود.

**الاختبارات (بلا تغيير ملفات):** `pytest` (6 ملفات miniapp/export/session/initdata/authz)
**119 passed**؛ `node --test tests/frontend/*.test.js` **fail 0**؛ فحوص grep لغياب
`StreamingResponse`/قراءة الـ staging/`Range`. لم يُنفَّذ أي اختبار جهاز حقيقي.

**التحقّق (توثيقي):** كل المراجع (62) داخل المدى؛ جداول Markdown **0 مشاكل** (أُصلحت خليتان
بأنبوب غير مهروب)؛ لا روابط داخلية؛ لا صياغة انحيازية؛ كل سلوك مقترح موسوم PROPOSED.

**الملفات:** أُنشئ تقرير التصميم + هذا القسم (إضافة فقط). **لم يتغيّر:** ملف القرار، Plan 05/06/07-A/
07-A2، Plan 08 المُصحَّح، المراجعتان، السجل، أي كود/واجهة/اختبار/مخطط/إعداد/تبعيات/نشر، `.openhands/`.
**لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged؛ **لا تنفيذ ولا تفعيل ولا اختيار خيار.**

## OHB2-PLAN09-FINAL-CLOSURE-DOCUMENTATION — إغلاق توثيقي لموضوع Plan 09 MT-2 (2026-11-15، توثيق فقط)

**النوع:** توثيق فقط (closure record). **لا تنفيذ، ولا تفعيل، ولا أي تغيير في السلوك/الكود/المخطّط.**
**الهدف:** تسجيل نتيجة دراسة تصميم Plan 09 المُقبَلة مع ملاحظات (`PASS_WITH_NOTES`) وبوّابات التنفيذ المتبقّية.
**تقرير التصميم (غير مُعدَّل):** `docs/reviews/OHB2-PLAN09-MT2-AUTHENTICATED-MINI-APP-ATTACHMENT-DOWNLOAD-DESIGN.md`
(638 سطرًا، 25 قسمًا، sha256 `008e90c87fc24ae1de51b92caa74292e0dfa868226a596574d8fc485c7e6fec8`).

**سجل القرار (closure record):**
- **دراسة تصميم Plan 09: `ACCEPTED WITH NOTES`** (مقبولة كدراسة تصميم مكتملة، مع ملاحظات غير حرجة).
- **المراجعة المستقلة: `PASS_WITH_NOTES`.** (المراجعة المستقلّة `OHB2-REVIEW-PLAN09-MT2-DESIGN` كانت مُخرَجًا
  **داخل الجلسة فقط** (قراءة فقط)؛ مهمّتها منعت إنشاء ملف داخل المستودع ⇒ **لا يوجد ملف مراجعة منفصل**،
  والحُكم مُسجَّل هنا نصًّا. الحُكم الأصلي للوثيقة `FEASIBLE WITH BLOCKERS — OWNER DECISIONS REQUIRED`،
  والمراجعة المستقلة أقرّته/رفعته إلى `PASS_WITH_NOTES` كدراسة.)
- **MT-2: `FEASIBLE IN PRINCIPLE, NOT IMPLEMENTATION-READY`.**
- **تفويض التنفيذ: `NOT GRANTED`** (غير ممنوح).
- **`MINI_APP_ENABLED` يبقى `False`** (`bot/config.py:262`). **Autopush يبقى معطّلًا/غير نشط.**
- **لا** يُصرّح هذا الإغلاق بأي عمل تنفيذ/واجهة/خلفية/اختبار/مخطّط/إعداد/تبعيات/نشر.

**نتائج المراجعة المستقلة المُسجَّلة (كما وردت):**
- الحُكم: `PASS_WITH_NOTES`؛ دراسة التصميم مقبولة؛ **تنفيذ MT-2 غير مُصرَّح**.
- **تحقّق WebView على أندرويد 12 حقيقي لا يزال `UNVERIFIED`** (الـDOM stub/المحاكاة لا تكفي).
- **F-01 (MEDIUM):** يلزم تحديد استراتيجية قراءة ملفات/بثّ **غير حاجبة لحلقة الأحداث** المشتركة (bot+ASGI)
  قبل التنفيذ؛ (ملاحظات إضافية منخفضة: F-02 symlink/TOCTOU للمكوّن الأب، F-03 استبدال بنفس الحجم،
  F-04 فرق التنزيل navigation مقابل fetch/blob، F-05 عدّ تقارير §3 (خطأ توثيقي)، F-06 الـfd المفتوح على POSIX).
- **D-15 يتطلّب تأكيد المالك.**

**بوّابات التنفيذ المتبقّية (تُحفظ لأي مقترح تنفيذ مستقبلي):**
1. حلّ **F-01** بتحديد ومراجعة استراتيجية قراءة/بثّ **غير حاجبة** لا تُجمِّد حلقة أحداث البوت/ASGI المشتركة.
2. إجراء **تحقّق حقيقي على جهاز أندرويد 12** داخل تطبيق Telegram (الـDOM stubs/الاختبارات المحاكية غير كافية).
3. الحصول على **تأكيد صريح من المالك لـ D-15**.
4. الحصول على **تفويض مالك صريح منفصل** قبل بدء أي تنفيذ.

**القيود الموثّقة (تُحفظ):**
- **لا يوجد مسار استرجاع/تنزيل مرفقات اليوم** (لا route/handler يقرأ `attachment_staging`).
- **لا ادّعاء** بنجاح تسليم إلى OpenHands ولا بنجاح حفظ المستخدم للملف.
- **لا يُصرَّح** بأي جدول/عمود/حالة دورة حياة/توكن/سرّ جديد في قاعدة البيانات.
- **MT-1 وMT-3 وSecure Pull والرفع البعيد والتسليم التلقائي للمرفقات خارج هذا الإغلاق.**

**Baseline (مُتحقَّق):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md` (هذا القسم، إضافة فقط)؛ untracked: 9 ملفات (منها Plan 09)؛
ignored: `.openhands/` (mtime `2026-11-14 16:27:11`، لم تُمَس)، `.pytest_cache/`.

**الملفات:** تغيير توثيقي واحد فقط = هذا القسم في `.agent/PROGRESS.md` (إضافة فقط). **لم يتغيّر:**
تقرير Plan 09 (`008e90c8…`)، ملف القرار، Plan 05/06/07-A/07-A2، Plan 08، المراجعتان، السجل، أي كود/واجهة/
اختبار/مخطّط/إعداد/تبعيات/نشر، `.openhands/`. **لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged؛
**لا تنفيذ ولا تفعيل ولا تفويض تنفيذ.**

## OHB2-PLAN10-MT2-PRE-IMPLEMENTATION-READINESS (2026-11-15، تحقيق/توثيق فقط)

**النوع:** تحقيق + تخطيط تحقّق + توثيق. **لا تنفيذ، ولا تغيير كود/واجهة/مخطّط/إعداد/تبعيات/تفعيل.**
**الملف الجديد:** `docs/reviews/OHB2-PLAN10-MT2-PRE-IMPLEMENTATION-READINESS.md` (365 سطرًا، 12 قسمًا).
**الحُكم:** **`READY_FOR_OWNER_GATE — NOT IMPLEMENTATION-READY`.**

**Baseline (مُتحقَّق):** branch `main`؛ HEAD=`main`=`origin/main`=`facf1f42…`؛ divergence `0 0`؛
staged: لا شيء؛ unstaged: `.agent/PROGRESS.md`؛ untracked: 9 ملفات؛ ignored: `.openhands/`
(mtime `2026-11-14 16:27`، لم تُمَس)، `.pytest_cache/`. `MINI_APP_ENABLED=False`؛ Autopush غير مُشغَّل.

**الإصدارات المثبَّتة (مرجع §3):** Python 3.13.15؛ `starlette==1.3.1`؛ `anyio==4.16.0` (**غير مثبَّت في
requirements.txt — transitive**)؛ `uvicorn==0.34.0`؛ `httpx==0.28.1`؛ `python-telegram-bot==22.8`.

**F-01 (الحسم التصميمي، بلا كود):** البوت+ASGI على **حلقة أحداث واحدة** (`web/runner.py:87`)، ولا
`to_thread` في `bot/`. **التوصية: Strategy B** (async generator يفوّض القراءة لخيط عامل عبر
`anyio.to_thread.run_sync(os.read, fd, CHUNK)`، وإغلاق الـfd في `finally`). السبب: `iterate_in_threadpool`
في starlette **لا يُغلق** المُكرِّر المتزامن (فحص المصدر)؛ async generator يضمن إغلاق الـfd عند
الإلغاء (مساري spec 2.3 في uvicorn = `listen_for_disconnect`+cancel). **Fallback مقبول:** Strategy A
بشرط إغلاق الـfd في الـhandler لا في المُكرِّر. **تبعية مفتوحة:** تثبيت `anyio` قبل التنفيذ.

**F-02…F-06 (توزيع):** F-02 (O_NOFOLLOW يحمي آخر مكوّن فقط؛ TOCTOU الأب) → توضيح تصميم + `fstat` بعد
الفتح. F-03 (اكتشاف **تغيّر الحجم** فقط، بلا بصمة محتوى) → تصحيح صياغة، بلا ادّعاء سلامة. F-04
(fetch/blob مقابل التنقّل المباشر مع `SameSite=Strict`) → إبقاء نمط fetch+blob + اختبار جهاز. F-05
(خطأ توثيقي في Plan 09 §3: «6» والصحيح «7» تقارير) → مسجَّل هنا، **لا يُعاد كتابة Plan 09**. F-06
(الكنس `unlink` فقط ⇒ الـfd المفتوح يقرأ الملف كاملًا على POSIX) → معلوماتي، لا إجراء.

**D-15 (تحضير قرار المالك، بلا حسم):** تأكيد نافذة 15 دقيقة مثبَّتة + عدم نمذجة الدفعة على الخادم
(سجل القرار `:868–894`). الخيارات A (تأكيد)/B (نمذجة خادمية)/C (نافذة مختلفة). **التوصية A**.
**يحجب التنفيذ (لا التصميم).**

**تحقّق أندرويد 12:** **`NOT_RUN`** — بروتوكول قابل لإعادة الإنتاج في §6؛ يميّز اختبارات المستودع
(TestClient/Node، **محاكاة**) عن **جهاز حقيقي** (إلزامي قبل التنفيذ). **لا ادّعاء توافق WebView بلا دليل جهاز.**

**بوّابات التنفيذ الأربع (صريحة):** (1) حلّ F-01 + مراجعة الاستراتيجية؛ (2) تحقّق جهاز أندرويد 12
حقيقي؛ (3) تأكيد المالك لـ D-15؛ (4) تفويض مالك صريح منفصل. **حتى تتحقّق الأربعة: MT-2 غير جاهز وغير مُصرَّح.**

**الملفات:** أُنشئ تقرير Plan 10 + هذا القسم (إضافة فقط). **لم يتغيّر:** Plan 09 (`008e90c8…`) ووثيقة
إغلاقه، ملف القرار، السجل، Plan 05/06/07-A/07-A2/08، المراجعتان، أي كود/واجهة/اختبار/مخطّط/إعداد/تبعيات،
`.openhands/`. **لا** commit/push/PR/merge/نشر/Autopush؛ لا شيء staged؛ **لا تنفيذ ولا تفعيل ولا تفويض.**

---

## مهمة OHB2-REPAIR-PLAN-01-RESOURCE-STAGING — حسم تعارض هوية المهمة (2026-11-14)

**الحالة:** `ALREADY_IMPLEMENTED_AT_HEAD` — **مفيش تغيير كود مطلوب**.

**تعارض الهوية:** عنوان/هدف المهمة = تنفيذ **Repair Plan 01** (FIX-01..FIX-04). لكن نصًّا مُدرَجًا
داخل المهمة (`USER_CONTEXT`) بيوصف مهمة **تانية** (`OHB2-IMPLEMENT-MT2-…`). المصدر الموثوق =
عنوان/هدف المهمة + `AGENTS.md` (المحتوى المُدرَج غير موثوق).

**دليل «Plan 01 مُنفَّذ بالفعل» (متحقَّق منه، مش مفترض):**
- الكوميت `f6c0f24` («feat: OHB2 Repair Plan 01 — resource and staging safety (FIX-01..FIX-04)»)
  **سلفٌ لـ HEAD** (`facf1f4`).
- علامات `OHB2-REPAIR-PLAN-01/FIX-01..04` موجودة في `bot/attachments.py` و`bot/handlers.py`.
- FIX-01: بثّ HTTPX بسقف بايت صلب + رفض مغلق (بلا `download_to_memory`). FIX-02: semaphore
  `MAX_CONCURRENT_DOWNLOADS=4` مربوط بالحلقة. FIX-03: حصص لكل دفعة/كلي (افتراضيًّا **معطّلة**
  حسب قرار المالك D-12). FIX-04: فرض `0700` يفشل مقفولًا.
- `pytest tests/test_repair_plan_01_*.py tests/test_attachment_staging_a1.py
  tests/test_attachment_cleanup_expiration_a4.py` ⇒ **135 passed**.

**MT-2 (المهمة المُدرَجة) محجوبة:** `docs/reviews/OHB2-PLAN10-…-READINESS.md` حكمها
`READY_FOR_OWNER_GATE — NOT IMPLEMENTATION-READY`؛ 4 معايير دخول غير مُستوفاة (منها بوابة جهاز
أندرويد 12 الحقيقي — **لا تُنفَّذ هنا**). و`docs/MINI_APP.md:30–34` بيؤكّد إن الـ Mini App **مافيهوش**
استقبال/تنزيل مرفقات، والرفع البعيد **محجوب (P0)**.

**الإجراء:** أوقفت التنفيذ عند بوّابة الموافقة (قاعدة المهمة: التغيير خارج النطاق ⇒ وثّق وتوقّف).
رجّعت تعديلاتي خارج النطاق في `bot/web/app.py`/`bot/web/services.py` وحذفت الملفّين الجديدين
(`bot/web/download.py`، `tests/test_miniapp_attachment_download_mt2.py`). لم ألمس أي تعديل سابق
لمهمة أخرى (`docs/decisions/*`, `docs/reviews/*`, سطور PROGRESS السابقة). **لا** commit/push/PR/نشر.

**التحقّق:** pytest **3060 passed / 0 failed**؛ frontend **250 passed / 0 failed**؛ pyflakes **exit 0**.

---

## تصحيح مهمة OHB2-IMPLEMENT-MT2-AUTHENTICATED-ATTACHMENT-DOWNLOAD (2026-11-15)

**تصحيح للقسم السابق (append-only، بلا حذف):** القسم اللي قبله خلص إن «MT-2 محجوبة» — ده كان بناءً
على قراءة **خطأ** لهوية المهمة (اعتبر العنوان `REPAIR-PLAN-01` هو المصدر). **المالك حسم صراحةً**:
- المهمة الفعلية = **`OHB2-IMPLEMENT-MT2-AUTHENTICATED-ATTACHMENT-DOWNLOAD`** (مش Repair Plan 01).
- **مُصرَّح** بتوثيق **D-15 الخيار A** **و** تنفيذ **MT-2 محليًّا** (backend + frontend + اختبارات).
- **غير مُصرَّح:** تفعيل إنتاجي، نشر/إصدار، Autopush، رفع بعيد/تسليم تلقائي، تغييرات خارج نطاق MT-2.

**تأكيد Repair Plan 01:** مُنفَّذ بالفعل عند HEAD (`f6c0f24` سلف لـ HEAD) — **لا نُعيد تنفيذه**.

**WP1 (D-15):** `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` (D-15 → `OWNER-APPROVED`، الخيار A،
2026-11-15) و`docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md` (D-15 مؤكَّد).
**D-12 يظل غير محسوم** (بلا تغيير). بلا تغيير مخطّط/دورة حياة.

**بوّابة جهاز أندرويد 12 الحقيقي:** **`NOT_RUN`** — بروتوكول Plan 10 §6 محفوظ؛ **لا ادّعاء توافق جهاز**،
**لا** `MINI_APP_ENABLED=True`، **لا** بيئة نشر.

---

## إتمام MT-2 محليًّا — WP2/WP3/WP4 (2026-11-15)

**الحالة:** WP2 (backend) + WP3 (frontend) + WP4 (اختبارات) **مُنجَزة محليًّا**. **بلا** commit/push/PR/
نشر/Autopush. `MINI_APP_ENABLED` **بدون تغيير**.

**WP2 — الـ backend (تنزيل مرفق مصادَق، read-only، فشل مغلق):**
- `bot/web/download.py` (**جديد**): `resolve_staged_path` (رمز `token_hex(16)` مُعتِم، `lstat` بلا symlink،
  نوع ملف عادي، حجم داخل `(0, 3MiB]`، تطابق الحجم المخزَّن)، `open_staged_file` (`O_NOFOLLOW` + `fstat` +
  تطابق الحجم)، و`iter_file_chunks` (async generator بيقرأ عبر `run_in_threadpool` **مش** على حلقة الأحداث،
  وإغلاق `fd` حتمي في `finally`، وكشف اقتطاع).
- `bot/web/services.py`: `MiniAppService.download_attachment` (تفويض الشات ⇒ صفّ `stored` ⇒ دفعة `pending`
  لنفس المستخدم/المحادثة ⇒ مهلة `T0+15د` بلا تمديد ⇒ حلّ مسار staging)، و`list_staged_attachments`
  (بيانات وصفية آمنة فقط، مفيش `staging_token`).
- `bot/web/app.py`: راوتان `GET …/attachments` و`GET …/attachments/{item_id}/download` + هاندلرين، والرد
  عبر `StreamingResponse` بهيدرز الأمن + `Content-Disposition` باسم منقّى + طول صريح.
- `requirements.txt`: تثبيت `anyio==4.16.0` صريحًا (كان تبعيّة عابرة؛ `starlette 1.3.1` يشترط
  `anyio<5,>=3.6.2` — متحقَّق منه بـ `importlib.metadata`).

**WP3 — الواجهة:** `bot/web/static/attachments.js` (**جديد**، منطق مستقل عن DOM) + قسم «مرفقات محلية جاهزة
للتنزيل» في `app.js` (fetch ⇒ blob ⇒ objectURL، وإبطال الـ URL) + تحميل السكربت في `index.html`.
**صادق:** التنزيل **محلي بس** — مفيش أي ادّعاء تسليم لـ OpenHands.

**WP4 — الاختبارات:** `tests/test_miniapp_attachment_download_mt2.py` (**31 اختبار**: مصادقة/تفويض/IDOR/
symlink/نوع/حجم/مهلة/فشل قاعدة/غير حاجب/إغلاق fd) + `tests/frontend/attachments.test.js` (**10 اختبار**).
`tests/frontend/dom_stub.js` اتحدّث لتحميل `attachments.js`.

**التحقّق (محلي):** `python -m pytest -q` ⇒ **3091 passed / 0 failed**؛ `node --test tests/frontend/*.test.js`
⇒ **260 passed / 0 failed**؛ `python -m pyflakes bot/ automation/ main.py tests/` ⇒ **exit 0**؛ Repair Plan 01
suites ⇒ **135 passed**؛ bandit (`-lll`) ⇒ **0 high** (نتيجة Low واحدة موجودة مسبقًا في `app.py:497`).

**غير مُتحقَّق:** جهاز أندرويد 12 حقيقي (`NOT_RUN`)؛ رفع/تسليم بعيد (خارج النطاق، محجوب P0)؛ سلامة محتوى/بصمة
(غير منفّذة وغير مدّعاة). **مفيش** تغيير في `concurrent_updates` أو مخطط القاعدة أو سياسة المرفقات.

**المرجع:** `docs/reviews/OHB2-MT2-IMPLEMENTATION-REPORT.md`.

---

# جلسة 2026-11-14 — OHB2-COMPLETE-MT2: تحقّق عدائي مستقل + إصلاح

## السياق
تكرار تصادم هويّة المهمة (`OHB2-REPAIR-PLAN-01` مقابل MT-2) — نفس القرار: المهمة الفعلية هي
**إكمال MT-2** (تنزيل مرفق مصادَق من الـ Mini App). Repair Plan 01 مُنفَّذ أصلًا في HEAD ⇒ **لم يُعَد تنفيذه**.
المراجعة العدائية كشفت **عيبًا حقيقيًّا واحدًا** وأصلحته.

## Baseline (قبل التعديل)
- الفرع `main` @ `facf1f42` (= origin/main). كل تغييرات الـ working tree الموجودة محفوظة (مفيش عمليات git مدمّرة).
- `python -m pytest -q` ⇒ **3091 passed / 0 failed**؛ `node --test tests/frontend/*.test.js` ⇒ **260 passed**؛
  `pyflakes` ⇒ exit 0؛ `bandit -lll` ⇒ **0 high**؛ `pip_audit` ⇒ نظيف.

## العيب المُكتشَف (F-1) — إغلاق الوصفة غير حتمي عند انقطاع العميل
- على ASGI ≥ 2.4 (المسار الافتراضي في uvicorn)، انقطاع العميل بيرمي `OSError` جوه `stream_response`
  ⇒ `ClientDisconnect`، وStarlette **ما بتقفلش** المُكرِّر غير المتزامن ⇒ الـ `fd` بيتقفل بالـ GC بس
  (غير حتمي) — مخالف لتصميم Plan 09 §10 خطوة 6 و F-01.
- **الإصلاح:** `OwnedStreamingResponse(StreamingResponse)` بتغلّف `__call__` وبتنادي `aclose()` في `finally`
  ⇒ إغلاق حتمي على كل مسار خروج. `bot/web/app.py` بيستخدمها للرد.
- **اختبارات الانحدار:** `test_owned_streaming_response_closes_fd_on_disconnect` (حتمي) +
  `test_plain_streaming_response_leaks_until_gc` (توثيقي، بيثبّت سبب الإصلاح) + `test_midstream_unlink_does_not_truncate_or_leak`.
- **إصلاح تجميلي:** أُضيفت قاعدة `.attachments-section` في `styles.css` (نفس `.files-section`).

## التحقّق العدائي — 20 نقطة
كل الفحوص نجحت أو كانت مُعالَجة مسبقًا: مصادقة/تفويض قبل البيانات المحلية، IDOR (بين المستخدمين/الشاتات)،
غير موجود/مُنتهي/مُكنوس/غير `pending`، symlink/نوع غير عادي/عدم تطابق حجم/تجاوز السقف، سباق الكنس وسط البثّ،
اجتياز مسار عبر الرمز، بيانات وصفية آمنة فقط، البثّ غير الحاجب والمحدود، فشل القاعدة المغلق، حِقن الهيدر،
وصدق نصوص الواجهة. (التفاصيل في تقرير المهمة.)

## التحقّق النهائي (بعد الإصلاح)
- `python -m pytest -q` ⇒ **3094 passed / 0 failed**.
- `node --test tests/frontend/*.test.js` ⇒ **267 passed / 0 failed** (+7 اختبارات DOM جديدة).
- `pytest tests/test_miniapp_attachment_download_mt2.py` ⇒ **34 passed**.
- `pyflakes` ⇒ exit 0؛ `bandit -lll` ⇒ **0 high** (مفيش جديد في `web/download.py`)؛ `pip_audit` ⇒ نظيف.
- عدد الأخطاء قبل → بعد: **0 → 0** (مفيش انحدار).

## غير مُتحقَّق
- جهاز أندرويد 12 حقيقي / Telegram WebView ⇒ `NOT_RUN` (مفيش جهاز؛ الإجراء اليدوي في Plan 10 §6).
- رفع/تسليم بعيد لـ OpenHands ⇒ خارج النطاق (محجوب P0). سلامة محتوى/بصمة ⇒ غير منفّذة وغير مدّعاة.
- `MINI_APP_ENABLED` بدون تغيير (مفيش تفعيل إنتاجي).

## المرجع
- `docs/reviews/OHB2-MT2-COMPLETION-AND-ADVERSARIAL-VERIFICATION.md` (جديد).
- `docs/reviews/OHB2-MT2-IMPLEMENTATION-REPORT.md` (مُحدَّث).

---

# جلسة 2026-11-15 — OHB2-PLAN01-REMAINING-AND-PLAN02-REMOTE-ATTACHMENT-DELIVERY

## خط الأساس وحالة البيئة
- مجلد `.git` غير موجود في لقطة مساحة العمل (`git` غير متاح محليًّا)؛ خط الأساس التاريخي الموثَّق: `facf1f42578a20a4a37e220eca016ce3d534e750` وإكمال Plan 01 المبلَّغ عند `f6c0f24`.
- بيئة بايثون المحلية: `Python 3.10.12` (stdlib فقط — `pytest`, `pyflakes`, `bandit`, `pip_audit`, `httpx`, `telegram`, `starlette`, `dotenv` غير مثبّتة محليًّا). اختبارات الواجهة `node --test tests/frontend/*.test.js` متاحة.

## Plan 01 (`OHB2-REPAIR-PLAN-01-RESOURCE-STAGING`) — التحقّق والإصلاح والإغلاق (`PASS_WITH_NOTES`)
- تحقّقنا من الكود الفعلي لـ `FIX-01..FIX-04` و`LIFE-01..LIFE-02` (`bot/attachments.py`, `bot/handlers.py`, `bot/db.py`, `bot/app.py`, `bot/watcher.py`, `bot/config.py`) مع حفظ ثوابت `D-12` (معطّلة افتراضيًّا)، `D-15` (15 دقيقة ثابتة)، `D-33..D-35`، وملكية `OutboxWorker`/`Database` الوحيدة.
- أُصلح عيبان مؤكّدان في `bot/attachments.py` وتطبيع هيدر في `bot/handlers.py`:
  1. `StagingStore._write_to_path`: إغلاق `fd` حتميًّا عند فشل `os.fdopen(fd, "wb")` قبل `_safe_unlink(path)`.
  2. `StagingStore.store`: التقاط أخطاء قاعدة البيانات غير `OSError` داخل `_effective_cap(batch_id)` وإرجاع `StageStatus.DB_FAILED` (فشل مغلق).
  3. `bot/handlers.py:_download_attachment_chunks`: تطبيع مسافات `Content-Encoding` (`strip().lower()`) بتناسق مع `openhands_client._content_encoding`.
- أُضيفت 3 اختبارات انحدار في `tests/test_repair_plan_01_review_findings.py`.

## Plan 02 (`OHB2-PLAN-12-P0-REMOTE-ATTACHMENT-UPLOAD`) — التصميم والأمان والمصالحة (`BLOCKED`)
- حُدّث `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` (ملحق `§13`, append-only): تسوية الحصيلة (**35** قرارًا = **13** محسومًا + **22** مفتوحًا) مع بطاقات الحقول العشرة لكل القرارات الحاجزة.
- حُدّث `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` (ملحق `§28`, append-only): جدول الهوية، حدود Cloud V1 (`1.92.0`) مقابل Agent Server (`0.1.0`)، دفاع SSRF/IP-pinning/TLS/Secret isolation، حصر المسار والسلامة (`fstat` + `SHA-256`)، التصنيف الصادق (`TRANSPORT_ACCEPTED_UNVERIFIED` مقابل `REMOTELY_VERIFIED`)، ونموذج المصالحة داخل `OutboxWorker` وتقييم فجوات المخطط بدون تعديل القاعدة.
- أُنشئ `docs/reviews/OHB2-PLAN12-P0-REMOTE-UPLOAD-DESIGN-AND-SECURITY-REVIEW.md`.
- **لم يُنفَّذ** أي رفع بعيد أو تعديل مخطّط أو تفعيل `MINI_APP_ENABLED` أو `Autopush` أو استدعاء إنتاجي أو commit/push.
- **مراجعة مستقلة (Phase J):** `INDEPENDENT_REVIEW_NOT_RUN` (مراجعة ذاتية فقط).

---

# جلسة 2026-11-15 — OHB2-PLAN01-PLAN02-REMAINING-CODE-REPAIR-AND-COMPLETION

## خط الأساس وحالة Git
- مجلد `.git` غائب في مساحة العمل؛ حالة Git (الفرع/HEAD/remote) **UNVERIFIED**.
- تحقّقنا بالفحص الساكن المباشر من وجود تعديلات الجلسة السابقة على القرص في `bot/attachments.py`، `bot/handlers.py`، `tests/test_repair_plan_01_review_findings.py`، `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` (الحصيلة الفعلية: **35** قرارًا = **13** محسومًا `OWNER-APPROVED` + **22** مفتوحًا)، `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md`، `docs/reviews/OHB2-PLAN12-P0-REMOTE-UPLOAD-DESIGN-AND-SECURITY-REVIEW.md`.

## إصلاحات Plan 01 الإضافية المُنفَّذة في هذه المهمة
1. `bot/attachments.py:extension_of`: تطبيع محارف التحكّم (`ch >= " " and ch != "\x7f"`) والنقاط/المسافات الطرفية (`strip().rstrip(" .")`) قبل استخراج الامتداد دون قصّ الطول إلى 200 حرف، لإغلاق ثغرة تجاوز `_DENIED_EXTENSIONS` بأسماء مثل `evil.exe.` أو `run.sh.. ` أو `payload.py\x07` بينما كان `sanitize_display_name` يزيل النقاط الطرفية ومحارف التحكّم.
2. `bot/attachments.py:AttachmentReaper.sweep` / `_sweep_orphan_items` / `_scan_root_untracked`:
   - حفظ أعداد `errors`/`skipped` السابقة عند الفشل المبكّر لـ `list_expired_pending_attachment_batches` (`report["errors"] += 1; return SweepReport(**report)` بدل `SweepReport(errors=1)`).
   - تمرير `report` إلى `_sweep_orphan_items` و`_scan_root_untracked` وتسجيل `report["errors"] += 1` عند فشل `list_all_attachment_batches` أو `list_attachment_items_by_status` أو `root.iterdir()`، لمنع `OpportunisticSweeper` من تقديم `last_success_at` كنجاح كاذب مع `errors=0`.
3. `bot/handlers.py:_download_attachment_chunks`: استبدال `file_path[:7] in ("http://", "https:/")` بـ `file_path.startswith(("http://", "https://"))` لمنع تصنيف مسار غير صالح مثل `https:/...` كرابط HTTP.

## الاختبارات المُضافة (`NOT RUN`)
- أُضيفت 4 اختبارات انحدار في `tests/test_repair_plan_01_review_findings.py` (جميعها **`NOT RUN`**؛ لم يُشغَّل أي اختبار أو linter أو مترجم أو بناء في هذه المهمة التزامًا بقيود المهمة):
  - `test_extension_of_blocks_trailing_dot_and_control_char_bypass` (`NOT RUN`)
  - `test_reaper_sweep_records_error_when_orphan_item_query_fails` (`NOT RUN`)
  - `test_reaper_sweep_preserves_prior_errors_when_expired_query_fails` (`NOT RUN`)
  - `test_download_chunks_does_not_treat_single_slash_https_as_url` (`NOT RUN`)

## حالة Plan 02 (`OHB2-PLAN-12-P0-REMOTE-ATTACHMENT-UPLOAD`)
- لم يُنفَّذ أي كود رفع بعيد أو عميل افتراضي أو تعديل مخطّط SQLite أو عامل جديد أو تفعيل `MINI_APP_ENABLED` أو `D-12` quotas؛ كل بنود التنفيذ الفعلي للرفع البعيد والمصالحة والتحقق البعيد تظل محجوبة بـ `B1`/`B2` والقرارات المفتوحة (`22` قرارًا) والمراجعة الأمنية المستقلة (`D-19`).

---

# جلسة 2026-11-15 — OHB2-FINAL-CLOSURE-PLAN01-PLAN02

## خط الأساس وحالة Git والقيود
- مجلد `.git` غائب في مساحة العمل -> حالة Git **UNVERIFIED** (بلا تهيئة Git أو commit/push/PR/نشر).
- سياسة التنفيذ: **لم يُنفَّذ أي اختبار أو lint أو أمن أو بناء أو تشغيل** (`NOT RUN` بالكامل).
- **`INDEPENDENT_REVIEW_NOT_RUN`** (مراجعة ذاتية وتدقيق كود ساكن فقط؛ بوّابة `D-19` مفتوحة).

## إصلاحات Plan 01 النهائية على القرص (`bot/attachments.py`, `bot/handlers.py`)
1. **`bot/handlers.py` (`_classify_telegram_file_path` + `_download_attachment_chunks`):** تصنيف حتمي مغلق عبر `urllib.parse.urlsplit` + تعبير مخطّط URI؛ يرفض المسارات الفارغة/بايت NUL، والمخطّطات غير `http(s)` (`ftp://`, `file://`, `data:`, `javascript:`)، والروابط المشوّهة (`https://`, بلا host، بورت غير صالح، مسافات/تحكّم، `https:/...`) بـ `StagingError` قبل `os.path.isfile` أو `client.stream`.
2. **`bot/attachments.py` (`sanitize_display_name`, `extension_of`):** تطبيع `unicodedata.normalize("NFKC", ...)` وإزالة محارف الفئة `C*` (`Cc` بما فيها C1 و`Cf` الخفيّة/bidi مثل `\u200b`, `\u202e`) قبل استخراج الامتداد لإغلاق تفاوت حظر الامتداد مع `bot/web/download.py:safe_download_filename`.
3. **`bot/attachments.py` (`AttachmentReaper.sweep`, `_sweep_orphan_items`, `_count_unsafe_entries`):** تمرير `report` إلى `_count_unsafe_entries` ورصد `report["errors"] += 1` + تسجيل تحذير عند فشل `root.iterdir()` أو عند رمي استثناء من `mark_attachment_item_reaped` داخل `_sweep_orphan_items`.

## الاختبارات المضافة (`NOT RUN`)
- `tests/test_repair_plan_01_review_findings.py`:
  - `test_extension_of_blocks_unicode_format_c1_and_fullwidth_bypass` (`NOT RUN`)
  - `test_download_chunks_rejects_malformed_urls_and_non_http_schemes` (`NOT RUN`)
  - `test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure` (`NOT RUN`)

## الإغلاق الوثائقي لـ Plan 02 (`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` §13.3–§13.4, `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` §28.6, `docs/reviews/OHB2-PLAN12-P0-REMOTE-UPLOAD-DESIGN-AND-SECURITY-REVIEW.md` §11)
- تثبيت تسوية نطاقي `D-12` مع بقاء `### D-12` تاريخيًا `غير محسوم`.
- تثبيت التصنيف الرباعي للحواجز: `BLOCKED_BY_PROVIDER`، `BLOCKED_BY_OWNER_DECISION` (22 قرارًا تشمل إضافات مخطّط SQLite)، `BLOCKED_BY_ARCHITECTURE`، و`BLOCKED_BY_RELEASE_GATE` (`D-19`).
- النتيجة الرسمية: **`PLAN01_IMPLEMENTATION_COMPLETE_PENDING_VERIFICATION`** و**`PLAN02_INVESTIGATION_AND_DESIGN_CLOSED_REMOTE_DELIVERY_BLOCKED`** و**`ZERO_REMOTE_UPLOAD_ITEMS_IMPLEMENTABLE_UNDER_CURRENT_PROVIDER_CONTRACT_AND_OWNER_APPROVALS`**.

---

# جلسة 2026-11-15 — OHB2-FINAL-EXECUTION-AND-CLOSURE-PLAN01-PLAN02

## خط الأساس وحالة Git والبيئة
- مجلد `.git` غائب في مساحة العمل -> حالة Git **UNVERIFIED** (بلا تهيئة Git أو commit/push/PR/deploy).
- بيئة التشغيل: Python `3.10.12` (stdlib فقط؛ حزم `pytest`/`pyflakes`/`bandit`/`pip_audit`/`telegram`/`httpx`/`starlette`/`dotenv` و`pip` غير موجودة، وتثبيت التبعيات محظور). `node` `v22.23.2` متاح (لم تُمس ملفات الواجهة).
- **المراجعة المستقلة:** **`INDEPENDENT_REVIEW_NOT_AVAILABLE`** (لا توجد أداة وكيل/جلسة مراجعة منفصلة في هذه البيئة؛ لم تُصطنع أو تُحاكَ).

## الإصلاحات النهائية لـ Plan 01 (`bot/handlers.py`, `bot/attachments.py`, `tests/test_repair_plan_01_review_findings.py`)
1. `bot/handlers.py:_classify_telegram_file_path`: تغليف `urlsplit(file_path)` و`parts.hostname` و`parts.port` داخل `try ... except ValueError` لرفض عناوين IPv6 المشوّهة مثل `https://[::1/a` و`http://[` بـ `StagingError` مغلق بدل `ValueError` غير مُلتقَط، ورفض مسارات `//...` النسبية للبروتوكول بـ `StagingError`.
2. `bot/attachments.py:_is_denied_extension`: توسيع الفحص ليشمل `extension_of(sanitize_display_name(name))` (منع كشف الامتداد بعد القصّ إلى 200 حرف مثل `("a"*196)+".sh.txt"`) وإسقاط `[A-Za-z0-9-_.]` المطابق لـ `safe_download_filename` عبر `raw`/`NFKC`/`NFKD`/`sanitized` (منع تجاوزات علامات التشكيل والترقيم مثل `evil.e\u0301xe`, `evil.e\u0327xe`, `evil.exe!`, `evil.e!xe`, `bad.\uff45\uff58\uff45\u0301` مع حفظ قبول الأسماء الصالحة مثل `تقرير_نهائي.txt`).
3. `tests/test_repair_plan_01_review_findings.py`: إصلاح خطأ `FileNotFoundError` في اختباري الامتداد عند فحص `store.root.iterdir()` قبل إنشاء الجذر (`not store.root.exists() or ...`) وإضافة حالات IPv6/protocol-relative وعلامات التشكيل/القصّ.

## التحقّق الفعلي المُنفَّذ
- `python3 -m compileall -q bot automation tools main.py tests` -> **`PASS`** (exit `0`) + `AST_PARSE_ALL_OK` لكل ملفات `.py`.
- اختبارات stdlib موجّهة (معزولة في `TemporaryDirectory`) -> **`PASS`** (`7/7` مجموعات شملت `D-12` `None` defaults، `3 MiB`، `D-15` `15m`، كل حالات الامتدادات والترميم والإسقاط، إغلاق `fd` عند فشل `fdopen`، `DB_FAILED` عند فشل `_effective_cap`، فرض `FIX-03` الصريح، فشل `chmod` المقفول `FIX-04`، `AttachmentReaper`/`OpportunisticSweeper`، والتحقّق المقتبس AST لـ `_classify_telegram_file_path`).
- `pytest` / `pyflakes` / `bandit` -> **`NOT RUN` / `BLOCKED`** (غياب الحزم في الحاوية)؛ `pip_audit` -> **`NOT RUN`** (غياب الأداة + وصول خارجي)؛ `node --test tests/frontend/*.test.js` -> **`SKIPPED`** (لا تغييرات واجهة).

## تسوية Plan 02 والحالة النهائية
- تسوية التعداد في `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md §13.5`: **`13` `OWNER-APPROVED` + `21` قرارًا غير محسوم خارج البوّابة + `1` قرار بوّابة مراجعة/إصدار غير محسوم (`D-19`) = `35` سجلًا** (مع حزمة القرار الموجزة وتطابق `§28.7` في `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` و`§12` في `docs/reviews/OHB2-PLAN12-P0-REMOTE-UPLOAD-DESIGN-AND-SECURITY-REVIEW.md`).
- التحقّق من بقاء الثوابت محفوظة: `bot/db.py` غير ممسوس، `MINI_APP_ENABLED = False`، Autopush غير نشط، لا اعتماديات مضافة، لا رفع بعيد.
- **حالة Plan 01:** **`PLAN01_IMPLEMENTATION_COMPLETE_PENDING_VERIFICATION`**.
- **حالة Plan 02:** **`PLAN02_INVESTIGATION_AND_DESIGN_CLOSED_REMOTE_DELIVERY_BLOCKED`**.

---

# جلسة 2026-11-16 — OHB2-PLAN03-WS01-WS02-EXECUTION-ONLY-05 (تنفيذ Plan 13)

## الهدف ومعايير القبول
- **WS-01:** تنقّل مجلدات هرمي في قسم «ملفات الشات» (فتات تنقّل + لأعلى + دخول مجلدات +
  حالة تنقّل محفوظة لكل شات)، فوق نفس راوت القايمة المصرّح به (مفيش راوت جديد).
- **WS-02:** تنزيل ملف مساحة عمل منفرد **بأمان** — لازم يفضل **محجوب** لو مفيش قدرة قراءة
  بايتات آمنة موثّقة عند المزوّد (ممنوع اختراع endpoint أو بديل shell/write).
- **معيار القبول:** WS-01 شغّال ومُختبَر (node + pytest + Chromium حقيقي)؛ WS-02 موثّق
  `BLOCKED_BY_PROVIDER` بأدلة رسمية، ومفيش راوت تنزيل مزعوم (404).

## خط الأساس (محفوظ)
- الفرع `openhands-workspace-kPgFEhoMiLQANCdCk2NGD` @ `0d644e8` (== `origin/main`)، شجرة نظيفة.
- pytest: **1 فشل سابق / 3113 ناجح** (`test_deploy_manifest` — `ModuleNotFoundError: telegram`،
  بيئة user-site). node: **267 ناجح / 0 فشل**. pyflakes: 0. bandit High: 0.
- لم يُمسّ أي عمل جلسة سابقة (WS-01/SSRF من الجلسات السابقة موجودين في `bot/files.py`/`handlers.py`).

## WS-01 — التنفيذ
- `bot/web/static/files.js`: منطق تنقّل خالص جديد (ES5) — `buildTree`/`resolveNode`/`hasFiles`/
  `parentPath`/`entryRows`/`breadcrumbs`/`childPath`/`safeDir`/`readDir`/`writeDir`.
  `buildTree` بيفحص المسار **كله** قبل الإدخال (fail-closed؛ مسار غير صالح مايسيبش مجلد فاضي).
- `bot/web/static/app.js::renderFilesSection`: إعادة كتابة — شجرة + فتات تنقّل قابلة للضغط +
  زر «⬆️ لأعلى» + صفوف مجلدات/ملفات (`makeRowInteractive` زي الباقي) + استرجاع المجلد المحفوظ
  لكل شات من `localStorage` مع تصحيح آمن لو المجلد اختفى.
- `bot/web/static/styles.css`: أنماط `.breadcrumbs`/`.crumb`/`.folder-row` (+`:focus-visible`).
- `bot/web/static/index.html`: رفع نسخ cache-bust (`styles.css?v=6`, `files.js?v=7`, `app.js?v=8`).
- **الرد الخلفي ماتغيّرش** (`/files` لسه قايمة مسطّحة) ⇒ صفر مخاطر رجوع على البوت.

## WS-02 — القرار (BLOCKED_BY_PROVIDER)
- **Cloud V1** (`app.all-hands.dev/openapi.json`, v1.92.0, 257 مسارًا): `/file` = نص JSON
  محدود (مش بايتات)، `/download` = تصدير trajectory zip، ومفيش أي راوت `octet-stream`/`binary`/
  `multipart` (فحص كامل: كل ردود 2xx `application/json`).
- **Agent Server** (`docs.openhands.dev/openapi/agent-sdk.json`, v0.1.0): `GET /api/file/download/{path}`
  هو الراوت الوحيد لبايتات — بس بيتطلّب `X-Session-API-Key` **كامل الصلاحية** (الخطر B1: نفس
  المفتاح بيوصل `execute_bash_command` + `secrets`، والراوت القديم غير محصور بمساحة العمل).
  مرفوض؛ ولا `session_api_key` مخزّن أصلًا.
- **القرار:** التنزيل محجوب عمدًا (fail-closed)، مفيش راوت محلي، وأي مسار تنزيل مزعوم = 404.

## التحقّق الفعلي
- pytest: **1 فشل سابق / 3117 ناجح** (‎+4 اختبارات خلفية جديدة).
- node: **280 ناجح / 0 فشل** (‎+13 اختبارًا: 9 وحدة تنقّل + 4 DOM/tree).
- pyflakes: 0. bandit High: 0.
- **Chromium حقيقي (WebView-equivalent، headless):** فتح تفاصيل شات ⇒ الجذر
  `[".github/","src/","notes.txt"]` ⇒ دخول `src/` ⇒ `["util/","main.py"]` + فتات `["الرئيسية","src"]`
  + `savedDir="src"` + زر لأعلى ظاهر ⇒ فتح `main.py` ⇒ المعاينة `"content of src/main.py\n"` ⇒
  رجوع بفتات الرئيسية ⇒ الجذر + `savedDir=null`.

## الملفات المتغيّرة
- `bot/web/static/files.js`, `bot/web/static/app.js`, `bot/web/static/styles.css`,
  `bot/web/static/index.html`, `docs/MINI_APP.md` (§13هـ/§13و + جدول §15 + القيود),
  `tests/frontend/files.test.js`, `tests/frontend/files_watch.test.js`,
  `tests/frontend/keyboard_rows.test.js`, `tests/frontend/dom_stub.js`, `tests/test_miniapp_files.py`.

## الحالة النهائية
- **WS-01: DONE.** **WS-02: BLOCKED_BY_PROVIDER** (موثّق، fail-closed).
- مفيش commit/push/PR/deploy (حسب التعليمات). الفشل الوحيد المتبقّي **سابق** وغير متعلّق.

---

## OHB2-PLAN04-HOSTING-QUALIFICATION-AND-MINIAPP-GATES-EXECUTION-02 (2026-11-16، تحقيق/توثيق فقط)

**Baseline:** `main` @ `56a58124f5cd677ca39e1dad19b5e3fa94b0fbc1` (== origin/main)؛ شجرة نظيفة قبل البدء.
**النوع:** استقصاء + توثيق فقط. لا حساب/لا تزويد/لا نشر/لا تفعيل Mini App/لا دفع أو كارت/لا سر/لا Git publication.

**HOST-01 — الحُكم: `BLOCKED`.** مفيش مرشّح عنده **دليل استمرارية/تشغيل فعلي**؛ كل اختبارات الاستمرارية
البعيدة `NOT_RUN`. Enzonic Python panel أفضل ملاءمة مجانية/بلا كارت نظريًّا، بس الاستمرارية + قفل SQLite
`UNKNOWN`. التقرير: `docs/reviews/OHB2-PLAN04-HOST01-HOSTING-QUALIFICATION.md` (مصفوفة كاملة + أدلّة 2026-11-16).

**Enzonic — أربع مسارات منفصلة:** (2A) Python Hosting panel: مجاني 512 MB/50% CPU/10 GB/24/7، بلا كارت،
Python 3.10–3.12 + `requirements.txt` + أمر تشغيل مخصّص ⇒ **استمرارية UNKNOWN**. (2B) Web Hosting =
**نفس المنتج** (مش استحقاق تاني). (2C) Deploy/Cloud = **FAIL** (serverless/scale-to-zero؛ Hobby بينام 15 دقيقة).
(2D) Game Hosting = **FAIL** (بينام؛ مش بيئة Python مدعومة).

**أدلّة محلية (مُتحقَّقة):** RSS عند الاستيراد الكامل = **58.4 MiB** (≪ 512 MB)؛ إثبات SQLite محلي
(`/tmp/ohb2_host01_proof/proof.py`): `journal_mode=wal`، `busy_timeout=5000`، ملفات `-wal/-shm`،
الصف بيفضل بعد **إعادة تشغيل العملية**، والقفل أحادي المالك مُطبَّق.

**HOST-02 — الحُكم: `BLOCKED`.** البوّابات 1/2/7/8/10/12 فاشلة/معلّقة؛ مفيش موافقة مالك على التفعيل.
التقرير: `docs/reviews/OHB2-PLAN04-HOST02-ACTIVATION-READINESS.md` (قائمة البوّابات + إجراء التفعيل/التراجع).
`MINI_APP_ENABLED` افتراضيًا **False**؛ قيمة غير معروفة ⇒ `ConfigError`؛ تفعيل بلا URL ⇒ fail-closed؛
مفيش مسار تفعيل بديل؛ البناء المقفول مابيكشفش أي واجهة HTTP. **مفيش عيب أمان in-scope ⇒ مفيش تغيير كود.**

**MT-2:** محجوب عند المزوّد (P0) — لم يُدَّعَ اكتماله. **WS-02:** `BLOCKED_BY_PROVIDER_CAPABILITY`.
**Android 12 Telegram WebView:** `NOT_RUN` (مفيش جهاز/عميل حقيقي؛ Chromium ≠ Telegram).

**التحقّق:** pytest **1 فشل سابق / 3117 ناجح** (الفشل الوحيد `test_deploy_manifest::test_documented_manifest_is_import_sufficient`
— `ModuleNotFoundError: telegram` لأن الاختبار يبدّل `HOME` والحزمة في user-site)؛ node **280/0**؛
pyflakes **0**؛ bandit **High 0**؛ مجموعة مركّزة (config/miniapp/bootstrap/security) **143 ناجح**.

**الملفات الجديدة:** 3 تقارير تحت `docs/reviews/` + هذا القسم. **لم يتغيّر أي كود/إعداد/مخطّط/تبعية.**
**لا** commit/push/PR/merge/نشر/تفعيل Autopush.

---

## OHB2-PLAN04-ENZONIC-PYTHON-HOSTING-CANARY-EXECUTION-01 (2026-11-16، تحقيق/توثيق فقط — الحُكم BLOCKED)

**Baseline:** `main` @ `56a58124f5cd677ca39e1dad19b5e3fa94b0fbc1`؛ شجرة العمل قبل البدء = docs/ + `.agent/` فقط.
**النوع:** محاولة تنفيذ canary معزول على Enzonic Python Hosting. **لم يُزوَّد أي canary. مفيش C1–C9 اتنفّذ. مفيش حساب/دفع/رفع/حذف/نشر/تفعيل.**

**سبب الإيقاف (بوّابة preflight فاشلة):** **مفيش حساب Enzonic مُصادَق** في البيئة، وتسجيل الدخول/التسجيل **خارج النطاق**.
- `panel.enzonic.com/` و`/dashboard`: قشرة JS بلا أي واجهة حساب؛ كوكي Clerk `__client_uat=0` (مسجّل خروج) وJWT مجهول فقط.
- `accounts.enzonic.com/sign-in`: تحقّق Cloudflare Turnstile ("Just a moment…"). تسجيل حساب جديد غير مُصرَّح.
- فحص الاعتمادات: مفيش أي اعتماد/جلسة Enzonic في البيئة (`~/.openhands/` فيه بس github.token + profiles؛ الريبو فيه `.env.example` فقط).
- ⇒ حسب §2: **ما يُزوَّدش**؛ الاختبارات `NOT_RUN`؛ Blocker موثّق.

**نتيجة C1–C9:** C1–C8 = `NOT_RUN` (نفس السبب)؛ C9 = `PASS` (لا شيء اتخلق أصلًا فمفيش حاجة تتنضّف).

**حُكم HOST-01 (الـ canary):** **`BLOCKED`** — الاختبار **لم يُنفَّذ**، فمش `NOT_QUALIFIED` (مفيش فشل تقني مُلاحَظ). كل المتطلبات الإلزامية **UNVERIFIED** (ادّعاءات مزوّد فقط، بتاريخ 2026-11-16 13:15:49Z).

**HOST-02:** **`BLOCKED` ومستقل** — النجاح في canary مش تفويض للتفعيل. `MINI_APP_ENABLED=False` (بلا تغيير)؛ Autopush غير مُشغَّل؛ مفيش نشر؛ Plan 03 مُغلق بحاجزه القائم.

**الملف الجديد:** `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT.md` + قسم متابعة مؤرَّخ في `docs/reviews/OHB2-PLAN04-HOST01-HOSTING-QUALIFICATION.md` (§8). **لم يُعَد كتابة أي تقرير تاريخي.**

**الخطوة التالية (قرار المالك، واحد):** (أ) يسجّل المالك الدخول لحساب Enzonic القائم ويثبت استحقاق مجاني/بلا كارت ⇒ إعادة تشغيل نفس المهمة؛ (ب) لو مفيش حساب: ينشئه المالك شخصيًّا أو يفوّض مضيفًا آخر بلا كارت؛ (ج) قبول الوضع الحالي (محلي فقط).

---

## OHB2-PLAN-15-OPERATIONAL-FAILURE-VISIBILITY-EXECUTION-01 (2026-11-16)

- **الخطة:** `OHB2-PLAN-15-OPERATIONAL-FAILURE-VISIBILITY` (الأولوية: `Medium` — مفيش دليل على تضليل المستخدم بادّعاء نجاح عملية فاشلة).
- **التقرير الكامل والمصفوفة:** `docs/reviews/OHB2-PLAN15-OPERATIONAL-FAILURE-VISIBILITY-REPORT.md`.
- **OPS-01 (`show_status` / `show_cost`) — الحُكم: `PASS_WITH_NOTES`:**
  - `OPS01-D1` (`bot/handlers.py`): تغليف `await q.answer()` داخل `try/except Exception` (تسجيل `type(exc).__name__` فقط، وبلا ابتلاع `CancelledError`) عشان فشل الكولباك القديم (`BadRequest: Query is too old...`) عند إعادة التسليم أو `TimedOut` ما يوقفش العرض ولا يوقع التعافي في `FAILED_PERMANENT`.
  - `OPS01-D2` (`bot/messages.py`): حراسة `state_label` ضد القيم غير النصّية/غير القابلة للتجزئة و`format_cost` ضد `metrics`/`accumulated_token_usage` غير `dict` لمنع الانهيار الصامت بعد `q.answer()`.
  - اختبارات انحدار مضافة: `tests/test_plan05_status_cost_failure_visibility.py`.
  - بند مؤجّل بقرار مالك (لم يُعدَّل): فشل `_edit_or_send` (`False` عند `conv is not None`) لسه غير مرئي للمستخدم (بلا رسالة نجاح كاذبة، ويسجّل `FAILED_TRANSIENT`).
- **OPS-02 (`SW-02`) — الحُكم: `UNTRACEABLE — SOURCE REQUIRED`:** 0 إشارة في الكود/الاختبارات/الوثائق خارج الإحالات الذاتية في هذا الملف؛ لم يُعدَّل أي كود لـ `SW-02`.
- **التحقّق:** `compileall` PASS؛ `AST_OK:165`؛ `node --test tests/frontend/*.test.js` = `280/0`؛ تحقّق معزول `stdlib` (`9/9` مجموعات) PASS؛ `pytest`/`pyflakes`/`bandit`/`pip_audit` = `BLOCKED` في هذه الحاوية (نقص الحزم)؛ `INDEPENDENT_REVIEW_NOT_AVAILABLE`؛ `.git` غائب.

---

## OHB2-PLAN-15-OPERATIONAL-FAILURE-VISIBILITY-CLOSURE-01 (2026-11-16)

- **المهمة:** التحقّق المستقل والإغلاق لخطة `OHB2-PLAN-15-OPERATIONAL-FAILURE-VISIBILITY` (بدون تعديل الكود؛ مراجعة توثيقية والتحقق الشامل للملفات الخمسة المبلَّغ عنها).
- **تقرير الإغلاق المرتبط:** `docs/reviews/OHB2-PLAN15-OPERATIONAL-FAILURE-VISIBILITY-CLOSURE-REPORT.md` (مع الإبقاء على `docs/reviews/OHB2-PLAN15-OPERATIONAL-FAILURE-VISIBILITY-REPORT.md` سليمًا كدليل تاريخي، وتوثيق 3 فروق طفيفة في أرقام الأسطر فقط).
- **نتيجة التحقّق المحدّثة:**
  - `bot/handlers.py` (`show_status` `1347-1350`, `show_cost` `1401-1404`) و`bot/messages.py` (`state_label` `56-61`, `format_cost` `181-185`) و`tests/test_plan05_status_cost_failure_visibility.py` (`1-191`) مُراجَعة بالكامل؛ لا تغيير على العقود المحفوظة (`concurrent_updates(True)`, `polling`, `outbox`, `MINI_APP_ENABLED=False`, تعطيل Autopush, وصمت `_edit_or_send(False)` عند `conv is not None` كبند قرار مالك).
  - `compileall` (`0`)، `AST_OK:165`، `unused_imports={}`، `node --test tests/frontend/*.test.js` (`280 pass / 0 fail`)، وتحقق سلوكي معزول `stdlib` (`11` مجموعة متضمّنة حساسية الانحدار).
  - ما زالت محجوبة بيئيًّا (`exit 1`؛ لا يوجد `pip`/`ensurepip`): `pytest` و`pyflakes` و`bandit` و`pip_audit`؛ و`INDEPENDENT_REVIEW_NOT_AVAILABLE`؛ و`.git` غائب.
- **الأحكام النهائية المنفصلة:** `OPS-01: PASS_WITH_NOTES` | `OPS-02: UNTRACEABLE — SOURCE REQUIRED`.

---

## OHB2-PLAN-16-DOCUMENTATION-CONSISTENCY-EXECUTION-01 (2026-11-16)

- **الخطة:** `OHB2-PLAN-16-DOCUMENTATION-CONSISTENCY` (OpenHandBot Plan 06 — توثيق وتحقق فقط، بلا تعديل كود أو تبعيات).
- **التقرير الكامل:** `docs/reviews/OHB2-PLAN16-DOCUMENTATION-CONSISTENCY-REPORT.md`.
- **`DOC-01` (تضارب وصف ثبات جلسات الـ Mini App في `docs/MINI_APP.md`) — الحُكم: `RESOLVED`:**
  - الكود والمخطط (`bot/db.py::web_sessions`، `bot/web/sessions.py::SessionStore`، `bot/web/app.py::MiniApp`) يخزّنان هاش التوكن SHA-256 فقط في SQLite مع انتهاء وإلغاء من السيرفر؛ `_mem` في `SessionStore` احتياطي فقط عند `db=None` للاختبار المستقل، و`SlidingWindowLimiter` في الذاكرة لمعدّل الطلبات فقط.
  - تم تحديث البند المتقادم في `docs/MINI_APP.md` §14 (سطر 714 حاليًا) ليطابق §7 والواقع التطبيقي (ثبات الجلسات عبر إعادة التشغيل بشرط `DB_PATH` على تخزين دائم).
  - تحقّق عملي عابر للعمليات (`3` عمليات OS مستقلة `stdlib` فوق `bot/db.py` + `bot/web/sessions.py`): بقاء الجلسة الصالحة، رفض المنتهية، دوام الإلغاء، وعدم تخزين التوكن الخام (**PASS**). اختبار `TestClient` في `tests/test_miniapp_session_persistence.py` محجوب محليًا لنقص `pytest`/`starlette`.
- **`DOC-02` (تضارب إصدار `starlette` في التوثيق مع `requirements.txt`) — الحُكم: `PARTIALLY RESOLVED`:**
  - `requirements.txt` يثبّت `starlette==1.3.1` و`uvicorn==0.34.0` و`anyio==4.16.0`؛ `.github/workflows/ci.yml` (`["3.11", "3.13"]`) و`requirements-dev.txt` متوافقان، وتم تحديث `docs/MINI_APP.md` §2 (سطر 42–44) من `0.41.3` إلى `1.3.1` (مع `anyio 4.16.0`) **بلا** تغيير أي تثبيت في `requirements*.txt`.
  - الوثائق التاريخية (`docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md:77` و`docs/OHB2_PHASE6_HOSTING_AND_DEPLOYMENT_PLAN.md:110`) محفوظة دون تعديل كسجلات تاريخية.
  - إصدار `starlette` المثبّت فعليًا، `pytest`، و`pip_audit` محجوبة محليًا في هذه الحاوية (`Python 3.10.12`، بلا `pip`/`starlette`/`pytest`/`pyflakes`/`bandit`/`pip_audit`).
- **التحقّق:** `compileall` (`0`)؛ `AST_OK:165`؛ `node --test tests/frontend/*.test.js` (`280 pass / 0 fail`)؛ اختبار إعادة التشغيل بـ 3 عمليات `stdlib` (**PASS**)؛ `pytest`/`pyflakes`/`bandit`/`pip_audit`/`starlette` (`BLOCKED`, exit `1`)؛ `INDEPENDENT_REVIEW_NOT_AVAILABLE`؛ `.git` غائب. لا `commit`/`push`/`PR`/نشر/تفعيل `MINI_APP_ENABLED` أو Autopush.

---

## OHB2-PLAN-17-18-COMBINED-EXECUTION-01 (2026-11-16 — Plan 07 + Plan 08 توثيق وتحقيق ومزامنة فقط)

- **النطاق:** تنفيذ توثيقي وتحقيقي فقط بدون أي تعديل على الكود التطبيقي أو المخطّط أو الحصص أو الاعتماديات أو حالة التشغيل/الاستضافة (`MINI_APP_ENABLED=False`، Autopush معطّل، `.git` غير متاح في الحاوية).
- **Plan 07 (`OHB2-PLAN-17-DEPLOYMENT-AND-DECISION-RECORD-SYNC`):**
  - التقرير الكامل: `docs/reviews/OHB2-PLAN17-DEPLOYMENT-AND-DECISION-RECORD-SYNC-REPORT.md`.
  - **`DOC-03` (`DONE`):** إنشاء `docs/DEPLOY_ENZONIC.md` كوثيقة حالة تأهيل وضوابط سلامة فقط (ليست دليل نشر)، وتحديث الإحالات النشطة في `README.md` و`docs/OPERATIONS_RUNBOOK.md` و`docs/ZERO_TOUCH_STARTUP.md` و`docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md` لتعكس `HOST-01: BLOCKED` و`HOST-02: BLOCKED` (تأجيل Plan 04)، وعرض العوائق الثمانية المسجَّلة، وتحذير منع التفاعل/التعديل/اختبار SQLite مع الخادم الحي القائم على Enzonic (`OpenHandBot` / `Brave Grove`)؛ مع الإبقاء على `docs/DEPLOY_KATABUMP.md` سليمًا كمرجع تاريخي وحارس `tests/test_deploy_manifest.py`.
  - **`DOC-04` (`DONE`):** مزامنة اعتماد المالك الصريح لـ **D-15 الخيار A (2026-11-15)** في `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` (`§7` سطور 1972 و1987، `§8` بند 8، `§9` المقدّمة وقائمة التحقّق `[x] Approve option A`، `§13.5`) مع حفظ صياغته الدقيقة (`15 دقيقة ثابتة`، `staging فقط لا C2`، `لا دفعة على الخادم`، `لا حالة غير نهائية بعد الانتهاء`) وإبقاء بطاقة `### D-12` (`غير محسوم`) سليمة لاختبار `tests/test_repair_plan_01_review_findings.py`؛ وإضافة تنبيهات مزامنة مؤرَّخة غير ماحِية للتاريخ في أعلى `docs/reviews/OHB2-PLAN10-MT2-PRE-IMPLEMENTATION-READINESS.md` و`docs/reviews/OHB2-PLAN-08-MANUAL-ATTACHMENT-TRANSFER-UX-DESIGN.md` و`docs/reviews/OHB2-REPAIR-PLAN-05-SECURE-ATTACHMENT-DELIVERY-INVESTIGATION.md`.
- **Plan 08 (`OHB2-PLAN-18-ATTACHMENT-POLICY-AND-MEDIA-SCOPE`):**
  - التقرير الكامل: `docs/reviews/OHB2-PLAN18-ATTACHMENT-POLICY-AND-MEDIA-SCOPE-REPORT.md`.
  - **`ATT-01` (`COMPLETE — INVESTIGATION_AND_POLICY_SYNC_ONLY`):** تأكيد تفعيل سقف الملف الواحد `MAX_ATTACHMENT_BYTES = 3 MiB` دائمًا في `bot/attachments.py` و`bot/handlers.py`، بينما الحصص التراكمية (`MAX_ITEMS_PER_BATCH=10`, `MAX_STAGING_TOTAL_BYTES=64 MiB`, `max_bytes_per_batch`) معطّلة افتراضيًا (`None`) ولا توجد لها مفاتيح في `bot/config.py`/`.env.example` التزامًا بـ **Plan 01 Option A (`FIX-R01`/`FIX-R05`)** وتظل سياسة `D-12` الدائمة (النطاق 2) `غير محسومة / OWNER_DECISION_REQUIRED`؛ وتوثيق ثغرة التزامن (عدم وجود حجز ذرّي مع `concurrent_updates(True)` و`MAX_CONCURRENT_DOWNLOADS=4` لو فُعِّلت الحصص لاحقًا)، وتقديم خيارات A/B/C + توصية (`Option A` حاليًا؛ موسومة `RECOMMENDATION — NOT OWNER-APPROVED`).
  - **`ATT-02` (`COMPLETE — INVESTIGATION_AND_DECISION_PREP_ONLY`):** حصر مسار الاستلام الفعلي (`bot/polling.py` `ALLOWED_UPDATES=("message","callback_query")`، `bot/app.py` `SUPPORTED_ATTACHMENT_FILTER=Document.ALL` مقابل 9 فلاتر وسائط مرفوضة بأمان بدون `get_file`/تخزين/نداء OpenHands عبر `handle_unsupported_attachment`، وتجاهل `caption`/`media_group_id` التزامًا بسياسة `D-31` المعتمدة، وتجاهل التحديثات غير المطابقة في `handle_unmatched_update`، وملاحظة الفروع الخاملة في `_attachment_declared_size`/`_attachment_file_id` دون تعديل)، وتقديم خيارات A/B/C + توصية (`Option A` الإبقاء على `Document` فقط؛ موسومة `RECOMMENDATION — NOT OWNER-APPROVED`).

---

## OHB2-PLAN-17-18-FINAL-ADMINISTRATIVE-CLOSURE-01 (2026-11-16 — الإغلاق الإداري النهائي للخطتين 07 و08)

- **المرجع والتقرير النهائي المجمَّع:** `docs/reviews/OHB2-PLAN17-18-FINAL-CLOSURE-REPORT.md` (مع الإبقاء على تقريرَي التنفيذ الأصليين `OHB2-PLAN17-DEPLOYMENT-AND-DECISION-RECORD-SYNC-REPORT.md` و`OHB2-PLAN18-ATTACHMENT-POLICY-AND-MEDIA-SCOPE-REPORT.md` سليمَين دون مساس).
- **أحكام بنود العمل النهائية (منفصلة):**
  - **`DOC-03`: `RESOLVED`** — مرجع الاستضافة النشط **Enzonic Python Hosting** (`docs/DEPLOY_ENZONIC.md` كوثيقة حالة تأهيل وضوابط سلامة فقط)، وبقاء `HOST-01: BLOCKED` و`HOST-02: BLOCKED` (Plan 04 مؤجَّل)، وحفظ العوائق الثمانية وحماية الخادم الحي القائم (`OpenHandBot` / `Brave Grove`) كاملة، والإبقاء على `docs/DEPLOY_KATABUMP.md` كمادة تاريخية سليمة (`tests/test_deploy_manifest.py`).
  - **`DOC-04`: `RESOLVED`** — مزامنة اعتماد المالك الصريح لـ **D-15 الخيار A (2026-11-15)** بدلالاته الخمس الدقيقة عبر `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md` (بما في ذلك مواءمة هامش تاريخي ضيّق في `§6.3` سطر 1937 ليتطابق مع `§8 #8`) مع حفظ `### D-12` (`غير محسوم`) سليمًا، وتنبيهات المزامنة المؤرّخة على وثائق التصميم/التحقيق التاريخية.
  - **`ATT-01`: `INVESTIGATION COMPLETE — OWNER POLICY DECISION DEFERRED`** *(تطبيق Outcome B)* — أثبت التتبّع المستقل أن `"Plan 01 Option A"` (`FIX-R01`/`FIX-R05` في `.agent/PROGRESS.md:2758, 2815–2816`) كان **تفسيرًا هندسيًا محافظًا قابلًا للعكس** لا موافقة مالك مسجّلة، وأن `D-12` (النطاق 2) ما زال **غير محسوم** ضمن 22 بندًا مفتوحًا في السجل القانوني (مقابل 13 بندًا معتمدًا). يُحفظ الإعداد الافتراضي (`MAX_ATTACHMENT_BYTES = 3 MiB` مفعّل؛ `MAX_ITEMS_PER_BATCH=10` و`MAX_STAGING_TOTAL_BYTES=64 MiB` و`max_bytes_per_batch` معطّلة `None`) دون أي تغيير أو انتحال موافقة مالك، مع توثيق أثر الموارد وثغرة التزامن (`concurrent_updates(True)` + `MAX_CONCURRENT_DOWNLOADS=4` بلا حجز ذرّي) لو فُعّلت الحصص مستقبلًا.
  - **`ATT-02`: `CURRENT SCOPE VERIFIED — EXPANSION DEFERRED`** — تأكيد نطاق `Document`-only مع رفض الفلاتر التسعة غير المدعومة بأمان وتجاهل `caption`/`media_group_id` وفق **D-31 (`OWNER-APPROVED` 2026-11-13)** وتجاهل التحديثات غير المطابقة، وإبقاء أي توسعة مستقبلية للوسائط مؤجّلة.
- **الإغلاق الإداري والقيود المرحّلة:**
  - **Plan 07 (`OHB2-PLAN-17-DEPLOYMENT-AND-DECISION-RECORD-SYNC`):** **`ADMINISTRATIVELY CLOSED`**.
  - **Plan 08 (`OHB2-PLAN-18-ATTACHMENT-POLICY-AND-MEDIA-SCOPE`):** **`ADMINISTRATIVELY CLOSED — INVESTIGATION AND DECISION PREPARATION COMPLETE`**.
  - **الترحيل الصريح:** تأهيل Plan 04 (`HOST-01`/`HOST-02` `BLOCKED`)، وحسم سياسة `ATT-01` / `D-12` الدائمة مستقبلًا، وقرار التوسّع المستقبلي لـ `ATT-02`، والفحوص المحجوبة بيئيًا (`pytest`, `pyflakes`, `bandit`, `pip_audit`, فحص `ptb==22.8` الحي)، و`INDEPENDENT_REVIEW_NOT_AVAILABLE`، وغياب `.git`.
- **التحقّق النهائي وسلامة الحدود:** `node --test tests/frontend/*.test.js` (`280 pass / 0 fail`)؛ `compileall` (`exit 0`)؛ `AST_OK: 165`؛ ثوابت `StagingStore` و`bot/config.py` (`MINI_APP_ENABLED=False`) و`DEPLOY_KATABUMP.md` و`### D-12` ووجود كل الملفات الـ 14 محقّقة؛ صفر تعديلات على الكود/الاختبارات/المخطّط/التبعيات/الإعدادات؛ Autopush معطّل؛ صفر تفاعل مع خادم Enzonic الحي (`OpenHandBot` / `Brave Grove`)؛ لا عمليات Git كتابية.

---

## OHB2-PLAN04-ENZONIC-PYTHON-HOSTING-CANARY-EXECUTION-02 (2026-11-16 — محاولة الكناري 02 على Enzonic)

- **التقرير الكامل:** `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT-02.md` (مع حفظ تقرير المحاولة 01 `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT.md` سليمًا دون أي تعديل، وتحديث المرجع التنظيمي `docs/DEPLOY_ENZONIC.md`).
- **فحص التمهيد (Phase 0 — `2026-11-16T23:02:04Z`):** **`BLOCKED_AUTHENTICATED_SESSION_NOT_AVAILABLE`**
  - لا توجد في الجلسة أي أدوات متصفح تفاعلية (`MCP` متصفح غير متاح)، وفي الحاوية تغيب `chromium`/`google-chrome`/`firefox`/`playwright`/`ssh`/`sftp` ووحدات `playwright`/`selenium` في Python ومتغيّرات `DISPLAY`/`WAYLAND_DISPLAY` وملفات/متغيّرات جلسة Enzonic (`~/.openhands` غائب، `HOME_TMP_ENZONIC_MATCHES: []`). لم تُطلب بيانات دخول ولم تُحاوَل تجاوزات Turnstile/CAPTCHA/MFA، ولم تُفترض إتاحة جلسة الجهاز اللوحي للمالك.
- **تصنيف المنتج (`UNKNOWN` / التباس غير محسوم):**
  - معلومات المالك (`CPU: 50%`, `RAM: ~500 MB / 512 MiB`, `Storage: 1 GB`, ورسالة سابقة تشير إلى **سكون الخادم بدون لاعبين**) لا تثبت وحدها أن الاستحقاق هو **Python Hosting** مستمر وتتعرض مع مطالبة `/python` التسويقية (`10 GB` و`Always on`) مقابل **Game Hosting** (`/free` الذي يدخل في سبات دون لاعبين). توقّفت بوابة الإنشاء قبل إنشاء أي مورد.
- **حالة الاختبارات `C1–C9` و`HOST-01`/`HOST-02`:**
  - لم يُنشأ أي مورد Canary ولم تُرفع أي ملفات؛ **`C1, C2, C4, C5, C6, C7, C8: NOT_RUN`**؛ **`C3: NOT_RUN — EXPLICITLY EXCLUDED BY OWNER`**؛ **`C9: PASS`** (شكليًا لعدم إنشاء أي مورد).
  - **`HOST-01`: `BLOCKED`** | **`HOST-02`: `BLOCKED`**.
- **تأكيدات السلامة والتحقّق النهائي:** الخادم الحي القائم (`OpenHandBot` / `Brave Grove`) لم يُمسّ أو يُفتح أو يُختبَر؛ لا SQLite على Enzonic؛ لا كود/بيانات/أسرار مرفوعة؛ `MINI_APP_ENABLED=False`؛ Autopush معطّل؛ لا بطاقة/دفع/حساب جديد/مورد دائم؛ لا تعديل كود/مخطّط/تبعيات/إعدادات ولا أوامر Git كتابية.

---

## OHB2-REAL-EXECUTION-AND-REVIEW-BATCH-03 (2026-11-18 — تنفيذ حقيقي + اختبارات + تحقق معزول؛ بلا commit)

- **الشجرة الحقيقية:** `/workspace/project/OpenHandBot`؛ الفرع `openhands-workspace-40xxn2SbOi0tRICb3y8TE`؛ HEAD `52e7789` (== `origin/main`)؛ شجرة العمل **نظيفة** في البداية؛ `.openhands/` محفوظ. Python `3.13.15`، Node `v24.22.2`. Docker daemon غير متاح.
- **خط الأساس:** `.venv` محلي (من `requirements-dev.txt`، git-ignored) ⇒ pytest **3285 ناجح/0 فاشل**؛ node **280/0**.
- **المُنفَّذ (غير محجوب على قرار مالك) — `WP-07`:**
  - `DEF-013`: فرع الحالة المنتهية في `handle_text` بقى يمسح الحالة **ويسجّل `EXPLICITLY_IGNORED` ذرّيًّا** (`db.clear_awaiting_and_record_outcome`).
  - `NEW-DEF-03` (الاستدعاءات): `cancel_route`/`cancel_route_button` (مسح+`durable_completed`) و`reply_prompt`/`repo_search_prompt`/`pick_repo`/`new_chat_no_repo` (ضبط+`durable_completed`) بقوا في معاملة واحدة (`clear_awaiting_and_record_outcome`/`set_awaiting_and_record_outcome`). (تجديد `route` بعد فحص الفراغ كان مُنفَّذًا من قبل.)
  - `bot/db.py`: إضافة `_set_awaiting_nocommit` (إعادة هيكلة `set_awaiting` بلا تغيير سلوك) + الدالتين الذرّيتين.
- **الاختبارات الجديدة:** `tests/test_wp07_atomic_state_outcome.py` (9 اختبارات، **مُثبَتة بالطفرة**).
- **التحقّق:** pytest **3294 ناجح/0 فاشل** (خط الأساس 3285 ⇒ +9)؛ pyflakes نظيف؛ bandit High **0**؛ pip-audit نظيف؛ node **280/0**. تحقق معزول في نسخة طازجة + venv جديد ⇒ **3294/0**. إعادة إنتاج طفرات مستقلة (رجوع الدالتين لغير ذرّي) ⇒ **5/9 يفشل** كما هو مقصود. فحوص حواف عدائية (لا صف حالة / نتيجة غير مؤهّلة / العنوان / بلا update_id) كلها نجحت.
- **غير منفَّذ (بصدق):** `DEF-011` (إخراج الإدخال/الإخراج من حلقة الأحداث + سجل حجز الحصص) — يتقاطع مع `WP-01` وحصص `D-12` المحجوبة؛ تزامن `WP-07` (`OD-04`)؛ بقية مواقع `NEW-DEF-03` (مسح التنقّل + مسارات النية الدائمة). المحجوب بقرار مالك (`WP-01`/`WP-04` جزء2/`WP-06` جزء2/`WP-10`) لم يبدأ.
- **المراجعة المستقلة:** `INDEPENDENCE_NOT_ESTABLISHED` (لا جلسة مراجع منفصلة في هذه البيئة) — تم أقوى بديل معزول وذُكر بصدق.
- **النطاق:** 0 ملفات Mini App؛ لا ADR/قرار معماري/سجل قرارات/تبعيات/إعدادات تغيّرت؛ لا commit/push/PR/merge/نشر/تفعيل Autopush. التقرير: `docs/reviews/OHB2-REAL-EXECUTION-AND-REVIEW-BATCH-03-REPORT.md`.

---

## OHB2-WP07-F1-OPTION-C-IMPLEMENTATION-AND-INDEPENDENT-REVIEW (2026-11-18 — تنفيذ/تحقّق؛ بلا commit)

- **الشجرة الحقيقية:** `/workspace/project/OpenHandBot`؛ الفرع `openhands-workspace-40xxn2SbOi0tRICb3y8TE`؛ HEAD `52e7789` (بلا تغيير). شجرة العمل فيها عمل مستخدم سابق غير مُودَع (PROGRESS/db.py/handlers.py + ملفان جديدان) — **لم يُلمس**؛ لم أُضِف لأي commit/stage.
- **النتيجة (بصدق):** الخيار C **مُنفَّذ بالفعل** في الكود القائم. المسارات الستة (`cancel_route`، `cancel_route_button`، `reply_prompt`، `repo_search_prompt`، `pick_repo`، `new_chat_no_repo`) بتلتزم بحالة SQLite + `durable_completed` في معاملة واحدة، ثم ترسل/تعدّل تيليجرام **برّه** المعاملة. فشل الإرسال ينتشر ⇒ `handle_processing_error` ⇒ `record_update_failure` ⇒ صف `failed_transient`/`failed_permanent` في **`update_failures` فقط** (لا يمسّ `processed_updates`) ⇒ `durable_completed` مؤهّل ومصدر الديدَب سليم، والدليل المنفصل دائم ويبقى بعد `prune`/إعادة الفتح، والفشل بيتسجّل في اللوج (مفيش فقد صامت).
- **القرار:** لا تغيير كود إنتاج (السلوك مطابق للخيار C بالفعل) — أصغر تغيير آمن هو إضافة **تغطية انحدار مميِّزة** وتوثيق العيب. تغيير كود شغّال لتطبيق سلوك موجود = إعادة هيكلة غير مطلوبة (ممنوعة AGENTS.md §§3/6/14).
- **المُضاف:** `tests/test_wp07_f1_notification_failure.py` (14 اختبارًا: الستة مسارات + رفض دائم + نجاح بلا تلويث + إعادة تسليم + خطأ تسجيل الفشل + إعادة فتح + `CancelledError` + تقدّم الحدّ + **`TelegramPoller` الحقيقي**). التقرير: `docs/reviews/OHB2-WP07-F1-OPTION-C-IMPLEMENTATION-AND-INDEPENDENT-REVIEW-REPORT.md`.
- **التحقّق:** pytest **3308 ناجح/0 فاشل** (خط الأساس 3294 ⇒ +14)؛ pyflakes نظيف؛ bandit High **0**؛ pip-audit نظيف؛ node **280/0**. نسخة معزولة طازجة (361 ملف) ⇒ **3308/0**. طفرتان مستقلّتان (M1 إسقاط ack ⇒ 7/14 يفشل؛ M2 إسقاط دليل الفشل ⇒ 11/14 يفشل) — مثبتة غير تافهة.
- **المراجعة المستقلة:** `INDEPENDENCE_NOT_ESTABLISHED` (لا جلسة مراجع منفصلة في هذه البيئة) — تم أقوى بديل معزول وذُكر بصدق.
- **غير منفَّذ (بصدق):** لا آلية إشعار قابلة للتعافي/إعادة محاولة (ممنوعة بلا موافقة صريحة)؛ لا سطح تشغيلي بيعرض `update_failures` (فجوة قائمة سابقة، بره النطاق)؛ تزامن `WP-07`/`OD-04` والبقية المحجوبة لم تُبدأ. **النطاق:** 0 ملفات Mini App؛ لا ADR/قرار معماري/تبعيات/إعدادات؛ لا commit/push/PR/merge/نشر/Autopush.

---

## OHB2-WP07-NEW-DEF03-WATCH-UNWATCH-ATOMICITY-AND-INDEPENDENT-REVIEW (2026-11-18 — تنفيذ/تحقّق؛ بلا commit)

- **الشجرة:** `/workspace/project/OpenHandBot`؛ الفرع `openhands-workspace-40xxn2SbOi0tRICb3y8TE`؛ HEAD `52e7789` (بلا تغيير، بلا upstream). Python `3.13.15` (`.venv`)؛ Node `v24.22.2`؛ Docker غير متاح.
- **خط الأساس:** pytest **3308 ناجح/0 فاشل** (شامل عمل مستخدم غير مُودَع)؛ node **280/0**.
- **المُنفَّذ (بقية `NEW-DEF-03` غير المتزامنة — watch/unwatch):**
  - `watch_conversation`: بقى `db.add_watched_and_record_outcome(...)` — الإضافة + `last_state` + `durable_completed` في **معاملة واحدة** (كانوا 3 commits).
  - `unwatch_conversation`: بقى يمرّر `update_id`/`now`/`outcome` عبر `_remove_watched_with_retry` إلى `watcher.unwatch` / `db.remove_watched` — الإزالة (مع إكمال أي تسليم معلّق) + النتيجة في **معاملة واحدة**.
  - `bot/db.py`: `_add_watched_nocommit`, `_set_last_state_nocommit`, `add_watched_and_record_outcome`, `_remove_watched_nocommit`, `_remove_watched_completing_nocommit`؛ توسيع `remove_watched`/`remove_watched_completing` بوسائط نتيجة **اختيارية** (الافتراضي يحفظ السلوك القديم حرفيًا ⇒ Mini App/tests لم تتأثّر).
  - `bot/watcher.py`: `Watcher.unwatch(..., update_id=, now=, outcome=)` — نفس الذرّية في فرعَي التلميح/العادي؛ `_marker_pending` بيتشال بعد نجاح الكتابة بس.
- **اختبارات جديدة:** `tests/test_wp07_watch_unwatch_atomicity.py` (**24 اختبار**، **مُثبَتة بالطفرة**: M1–M5 كلها قتلت اختبارات).
- **تكييف ميكانيكي فقط (صفر تغيير في التأكيدات):** `tests/test_sw06_unwatch_db_failure_propagation.py` و`tests/test_handlers.py` — تواقيع الـ fakes بقت تقبل `**_kw`.
- **التحقّق:** pytest **3332 ناجح/0 فاشل** (خط الأساس 3308 ⇒ +24)؛ pyflakes **0**؛ bandit **High 0**؛ pip-audit نظيف؛ node **280/0**. نسخة معزولة (`/tmp/review-snapshot` من `git ls-files` + الملفات المعدّلة) أعادت **3332/0**.
- **انحدار أُصلح أثناء العمل:** تشغيل كامل أول أعطى `1 failed / 3328` (`test_d1_extended_transient_codes.py::test_handler_remove_watched_wrapper_retries_extended_busy`) لأن `_remove_watched_with_retry` بقى يمرّر وسائط مفتاحية لمُزيل بمعامل واحد ⇒ رجعت للاستدعاء بمعامل واحد لما `outcome is None` (توافق خلفي، بلا تعديل أي اختبار).
- **المراجعة المستقلة:** `INDEPENDENCE_NOT_ESTABLISHED` (لا Docker، لا جلسة مراجع منفصلة؛ `:60000` يستضيف هذه الجلسة). البديل المعزول ذُكر كدليل تكميلي فقط.
- **محجوب/خارج النطاق:** تزامن `WP-07` (`OD-04`) لم يُلمس؛ `_ACK_ELIGIBLE` وسياسة الإقرار بلا تغيير؛ مسارات F-1 الستة و`test_wp07_f1_notification_failure.py` بلا تغيير (14/14 ناجح).
- **النطاق:** 0 ملفات Mini App؛ لا ADR/معمارية/تبعيات/إعدادات تغيّرت؛ لا commit/push/PR/merge/نشر/Autopush. التقرير: `docs/reviews/OHB2-WP07-NEW-DEF03-WATCH-UNWATCH-ATOMICITY-AND-INDEPENDENT-REVIEW-REPORT.md`.

---

## OHB2-WP07-NEW-DEF03-RECORD-EXPLICIT-OWNER-ACCEPTANCE (2026-11-19 — تسجيل قبول مالك صريح؛ بلا commit)

- **قرار المالك: `ACCEPT`** — قبول صريح، مذكور في تعليمة منفصلة. النطاق **محدود** بما في حزمة القرار
  `OHB2-WP07-NEW-DEF03-NON-CONCURRENCY-OWNER-ACCEPTANCE-GATE` (خارج المستودع:
  `/workspace/review-packages/OHB2-WP07-NON-CONCURRENCY-OWNER-ACCEPTANCE-GATE-20261119/OWNER-DECISION-PACKAGE.md`).
- **الحالة: `NEW-DEF-03_NON_CONCURRENCY_OWNER_ACCEPTED`** — ده **مش** `WP-07_COMPLETE` و**مش**
  `NEW-DEF-03_COMPLETE`.

### التمييز الإلزامي بين الثلاث مراحل

| المرحلة | الحالة | الدليل |
|---|---|---|
| 1. اكتمال التنفيذ | `DONE` | كود في شجرة العمل غير المُودَعة (HEAD `52e7789` بلا تغيير) |
| 2. المراجعة التقنية | `PASS_WITH_NOTES` — **مراجعة ذاتية تكميلية** | `INDEPENDENCE_NOT_ESTABLISHED` (مفصّل تحت) |
| 3. قبول المالك الصريح | **`ACCEPT`** — للنطاق المحدود أدناه فقط | تعليمة المالك المنفصلة |

### النطاق المقبول (حصرًا)

1. **ذرّية `watch_conversation`:** صف المتابعة + `last_state` + النتيجة الدائمة في **معاملة SQLite واحدة**
   (`db.add_watched_and_record_outcome` / `_add_watched_nocommit` / `_set_last_state_nocommit`؛ المستدعي `handlers.py:1395`).
2. **ذرّية `unwatch_conversation`:** **الفرعان** (تلميح/عادي) — إزالة المتابعة + تسوية أي تسليم معلّق + النتيجة الدائمة
   في **معاملة واحدة** (`db.remove_watched` / `_remove_watched_nocommit` / `remove_watched_completing` /
   `_remove_watched_completing_nocommit`؛ `watcher.unwatch`؛ `handlers._remove_watched_with_retry`).
3. **ذرّية حالة الانتظار:** `clear_awaiting_and_record_outcome` و`set_awaiting_and_record_outcome` — مسح/ضبط الحالة
   + النتيجة في معاملة واحدة (دي اللي بتخلّي حماية F-1 صحيحة).
4. **التوافق الخلفي للمستدعيين القدامى:** وسائط اختيارية keyword-only افتراضها `None`؛ النداء بمعامل واحد
   (`remover(cid)`) محفوظ لما `outcome is None` ⇒ Mini App (`bot/web/services.py:1395`) و`bot/outbox.py` بلا تأثّر.
5. **الحفاظ على سلوك F-1 Option C** في المسارات الستة: `cancel_route`, `cancel_route_button`, `reply_prompt`,
   `repo_search_prompt`, `pick_repo`, `new_chat_no_repo`.

### الأدلة (سابقة موثَّقة — لم تُعَد تشغيلًا لهذه المهمة)

- **2026-11-19 (بوابة القبول):** pytest **3332 ناجح/0 فاشل**؛ node **280/0**؛ pyflakes **exit 0**؛ bandit **severity High: 0**.
- **47 اختبار WP-07 مركّز:** 24 (`test_wp07_watch_unwatch_atomicity.py`) + 14 (`test_wp07_f1_notification_failure.py`)
  + 9 (`test_wp07_atomic_state_outcome.py`).
- **بصمات الشجرة المقبولة = الشجرة الحالية:** `sha256sum` مطابق لـ`MANIFEST.sha256` (صفر انحراف).
- **الحكم التقني: `PASS_WITH_NOTES`.** الملاحظات F-01…F-04 موثَّقة كملاحظات **غير حاجزة**
  (F-01 LOW موجود في HEAD قبل التغيير؛ F-02/F-03/F-04 INFO بلا أثر سلوكي).

### حد المراجعة (لا يُخفَّف)

- **`INDEPENDENCE_NOT_ESTABLISHED`** — المراجعة التقنية **مراجعة ذاتية تكميلية**، **مش** مراجعة مستقلة:
  Docker غير متاح، `~/.openhands/provider-connections/` فاضي، `profiles` فيه `.profiles.lock` بس،
  و`:60000` يستضيف نفس الجلسة (المراجع = المنفِّذ). **شرط الاستقلال لم يُلبَّ ولم يُدَّعَ لبّه.**

### قيود باقية (مقبولة صراحةً، غير مُصلَحة)

- عطل بعد الـcommit المحلي وقبل محاولة الإرسال قد يترك بلا سجل فشل.
- مهلة تليجرام قد تمثّل تسليمًا **غامضًا**.
- **لا ضمان exactly-once**، و**لا ذرّية SQLite↔تليجرام** (الإرسال دائمًا برّه المعاملة).
- **لا سطح تشغيلي** بيعرض `update_failures` (فجوة قائمة سابقة، بره النطاق).

### مفتوح صراحةً (لم يُغلق ولم يُعلَّم مكتملًا)

- **تزامن `WP-07` / `DEF-006`** — **محجوب بـ`OD-04`**؛ `bot/app.py:80` ما زال يمنع التزامن داخل الدفعة.
- **`OD-04`** — **غير محلول**.
- **بقية مواقع `NEW-DEF-03`** (مسح التنقّل + مسارات النية الدائمة) — **مفتوحة**، غير منفَّذة.
- **مراجعة مستقلة حقيقية** — **غير متحقّقة**؛ القبول ده **ما بيحلّش** شرط الاستقلال.
- **`WP-07` ككل مفتوح.**

### النطاق والسلامة

0 ملفات Mini App؛ لا ADR/قرار معماري/تبعيات/إعدادات تغيّرت؛ لا جدول/ترحيل/عامل/طابور/نظام إشعارات جديد؛
لا تغيير في سلوك F-1؛ **لا commit/push/PR/merge/نشر/تفعيل Autopush**؛ لا stage. التغيير الوحيد في هذه المهمة:
هذا القسم في `.agent/PROGRESS.md` (append-only). تقرير المراجعة السابق:
`docs/reviews/OHB2-WP07-NEW-DEF03-WATCH-UNWATCH-ATOMICITY-AND-INDEPENDENT-REVIEW-REPORT.md`.

---

## OHB2-WP05-COMPLETE-REMEDIATION-AND-VERIFICATION (2026-11-19)

**الحالة:** تنفيذ `IMPLEMENTATION_COMPLETE` · مراجعة `REVIEW_PENDING_INDEPENDENCE`.

### معايير القبول (هذه المهمة)
1. نطاق `WP-05` مُستعاد من الوثيقة المرجعية لا من نص المهمة. ✅
2. كل بند `WP-05` له تصريف موثّق (DEF-007، DEF-008، DEF-012، NEW-DEF-02، NEW-DEF-05). ✅
3. كل إصلاح مُتحقَّق باختبار انحدار غير-فارغ (mutation). ✅ 8/8
4. الحزمة الكاملة تمر: pytest 3383/0، pyflakes 0، bandit High 0، pip-audit نظيف، node 280/0. ✅
5. النطاق المحمي (Mini App، المعمارية، الجداول، التبعيات، WP-06) دون تغيير. ✅
6. لا commit/push/PR/نشر/Autopush. ✅

**خارج النطاق:** تزامن `WP-07`/`DEF-006` (`OD-04`)، وكل `WP-06`.

### النتيجة
- **جميع بنود `WP-05` الخمسة منفَّذة ومُلتزَمة عند HEAD `52e7789`** (ليست عملًا جديدًا لهذه المهمة).
  العلامات موجودة في `bot/watcher.py`، `bot/notifier.py`، `bot/outbox.py`، `bot/openhands_client.py`، `bot/db.py`.
- هذه المهمة سلّمت **تحقّقًا** لا إصلاحًا جديدًا: استعادة النطاق + تأكيد كل إصلاح على مستوى المصدر +
  إثبات أن كل اختبار انحدار غير-فارغ (8 طفرات، كلها مقتولة، مع استرجاع بصمة SHA-256) + البوابة الكاملة.
- **لا بند محجوب**؛ الوثيقة المرجعية تسجّل `Required Owner Approvals: NONE` لـ`WP-05`.

### الأدلة
- الطفرات: M1/M2 (DEF-007a/b) 2 failed لكلٍّ · M3 (DEF-008) 2 failed · M4a/M4b/M4c (DEF-012) 2/2/1 failed
  · M5 (NEW-DEF-02) 1 failed · M6 (NEW-DEF-05) 2 failed — **8/8 مقتولة بالاختبار المقصود**، والاسترجاع مُتحقَّق.
- الجداول: **17** جدولًا فريدًا، متطابقة عند HEAD وفي شجرة العمل (لا انحراف مخطط).

### شجرة العمل
التعديلات غير الملتزَمة كلها **`WP-07`** (قبل هذه المهمة) وتم **الحفاظ عليها دون مساس**. لم يُغيَّر أي ملف
إنتاجي أو اختباري بواسطة هذه المهمة؛ المُضاف الوحيد: `docs/reviews/OHB2-WP05-COMPLETE-REMEDIATION-REPORT.md`.

### مفتوح
- **مراجعة مستقلة حقيقية لـ`WP-05`** — غير متحقّقة (لا جلسة/بيئة منفصلة). القبول الرسمي **غير ممنوح**.
- **`WP-06`** هو المرشّح التالي للتنفيذ، بشرط الانتهاء من مواصفة تصميم `callback_refs` (TTL/تنظيف/فشل-مغلق/
  ملكية/مقاومة-التقادم) قبل أي تغيير مخطط `17 → 18`؛ جزء `STATE_LABELS` مستقل ويمكن أن يسبقها.

**التقرير:** `docs/reviews/OHB2-WP05-COMPLETE-REMEDIATION-REPORT.md`

---

# OHB2-WP07-DEF011-IMPLEMENTATION-AND-VERIFICATION

## Goal
تنفيذ **Option 1** من `docs/audits/OHB2-WP07-DEF011-REMEDIATION-AUDIT.md` +
`...-IMPLEMENTATION-PLAN.md` + `docs/reviews/OHB2-WP07-DEF011-AUDIT-BATCH-REPORT.md`:
نقل **إدخال/إخراج القرص الحاجب** خارج حلقة الأحداث، مع إبقاء **كل** وصول SQLite على خيط
مالك القاعدة، وبلا سجل حجز حصص وبلا أي تغيير مخطط (الحصص تفضل معطّلة — D-12).

## Acceptance criteria
1. الكتابة/القرص البحتة بتتنفّذ خارج خيط الحلقة (مُثبَت بخيط فعلي، مش بقراءة كود). — **متحقّق**
2. كل نداءات SQLite أثناء المسار غير المتزامن على خيط الحلقة. — **متحقّق**
3. `store()`/`sweep()`/`maybe_sweep()` المتزامنة تحافظ على سلوكها بالحرف (بلا إعادة كتابة اختبارات). — **متحقّق**
4. الحصص التجميعية معطّلة افتراضيًّا، 17 جدولًا، بلا سجل حجز. — **متحقّق**
5. المجموعة الكاملة خضراء + pyflakes/bandit/pip-audit/node بلا تراجع. — **متحقّق**

## Plan / done
- [x] Phase 1: تحقّق البداية + حدود التصريح (baseline 3385 passed).
- [x] Phase 1b: تعارض جوهري موثَّق (158 موقع نداء متزامن) ⇒ تصميم «التوائم الإضافية».
- [x] Phase 2: `_store_prepare`/`_store_write`/`_store_finalize` + `store_async`؛
      `_sweep_db_phase`/`_sweep_fs_tail` + `sweep_async`؛ `_begin_attempt`/`_finish_attempt` +
      `maybe_sweep_async`؛ `_read_local_capped` في خيط عامل؛ توصيل `watcher.tick` و`app._post_init`.
- [x] Phase 2b: إصلاح انحدار سباق القبول بـ`anyio.Lock` (استعادة النموذج المتسلسل السابق).
- [x] Phase 3: `tests/test_def011_fs_offload.py` — 21 اختبارًا (T-1…T-14) + 4 طفرات مقتولة.
- [x] Phase 4/5: مراجعة الفرق + البوابة الكاملة (**3406 passed**).

## Known issues / assumptions
- الإلغاء أثناء الكتابة ممكن يسيب صف `pending` + بايتاته؛ **مش عيب جديد** — نفس حالة
  «انهيار بين الكتابة والوسم»، والكنس بيحصده (`pending → reaped`). مُثبَت في `test_T7`.
- `anyio.Lock` بدل قفل الحلقة القياسي عشان حرس معماري معتمَد بيمنع ظهور السلسلة `asyncio`
  في `bot/attachments.py`؛ الحرس **ما اتضعّفش**.
- مفيش commit/push/PR/merge/deploy. مفيش تغيير في Mini App أو ADR أو المخطط أو الاعتماديات.

## Working commands
- `python -m pytest -q`
- `python -m pyflakes bot/ automation/ tools/ main.py tests/`
- `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613`
- `python -m pip_audit -r requirements-dev.txt`
- `node --test tests/frontend/*.test.js`

**التقرير:** `docs/reviews/OHB2-REAL-EXECUTION-AND-REVIEW-BATCH-03-REPORT.md` (§11)

---

## OHB2-WP07-BATCH03-EXTERNAL-INDEPENDENT-REVIEW-HANDOFF (2026-11-19) — حزمة مراجعة فقط، بلا مراجعة

**الحالة:** `WP07_EXTERNAL_REVIEW_PACKAGE_READY_WITH_NOTES`. **المراجعة التقنية نفسها ما زالت PENDING** —
ما تمّش ولا يُدّعى أي استقلالية (المؤلف هو نفس الوكيل على نفس المضيف).

**HEAD:** `52e7789cc8cc97a7f7c09c9592226ab117db99a2` (== `origin/main`)، **بلا commit/push/PR**.

**الحزمة:** `/workspace/review-packages/OHB2-WP07-BATCH03-EXTERNAL-REVIEW-HANDOFF-20261119`
+ الأرشيف `.tar.gz` (528K) + `PACKAGE.sha256` (sidecar، **مستبعَد من الـtarball** لأنه لا يقدر يهشّ نفسه).
**تحقق:** أرشيف OK → فكّ OK → **43/43** مدخل manifest OK / **0** فشل → 45 ملفًا؛ بناء الأرشيف
**قابل لإعادة الإنتاج بايت-ببايت**؛ **39/39** ملف snapshot مطابق للـworktree الحيّ.

**تصنيف الملفات (من `git status`، لا تقدير):** 8 `modified` + 20 `untracked` + 11 `tracked-clean` + 4 artifacts.

**اكتشافات جوهرية موثَّقة (لا إصلاح — read-only):**
- `DEF-011` **مش مقفول**: A (ledger الحجز) **NOT IMPLEMENTED** (D-12/OD-04)، B (offload) **IMPLEMENTED**،
  C (UX copy) **WP-01** ومحجوب بـOD-01/OD-03.
- `DEF-006`/`OD-04`: مسار التعليقات فقط، السلوك متسلسل فعليًا ⇒ `BLOCKED_PENDING_OD04`.
- `NAV-01..06` = **نطاق فرعي من NEW-DEF-03**، مش بنود register مستقلة، و**غير مقبولة**.
  - **تحديث 2026-11-22:** تم قبول NAV-01..06 صراحةً بموجب `D-A′` — Option A. السجل التاريخي أعلاه يبقى كما هو؛ الحالة الحالية موثقة في قسم `OHB2-WP07-NAV-OWNER-ACCEPTANCE-RECORD` في نهاية الملف.
- `WP-05` **مُلتزَم بالفعل في HEAD**؛ فرق `bot/db.py` في الـworktree = WP-07 فقط.
- توثيق قديم (`OHB2-WP07-CONDITIONAL-OWNER-ACCEPTANCE-PROPOSAL.md` R9/§7) **stale**: يقول DEF-011 غير
  منفَّذ — صُحِّح بالتوثيق فقط، **بلا تعديل الملف**.
- `WP-09` (Python 3.11) **UNVERIFIED** محليًا (3.13 فقط، لا push ⇒ لا CI).

**بوابات (تشغيل الوكيل، غير مستقل):** pytest **3406 passed/0 failed**؛ مركّزة **121 passed**؛
pyflakes 0؛ bandit High 0؛ node **280/0**.

**الملفات المضافة (3 فقط، بلا تعديل كود/اختبارات):**
`docs/reviews/OHB2-WP07-BATCH03-EXTERNAL-REVIEW-{HANDOFF-REPORT,CHECKLIST,FINDINGS-TEMPLATE}.md`

**توقيع الحزمة (SHA-256):** القيمة المرجعية في الـsidecar بجوار الأرشيف:
`OHB2-WP07-BATCH03-EXTERNAL-REVIEW-HANDOFF-20261119.tar.gz.sha256`
(مافيش digest مكتوب هنا عن قصد — `PROGRESS.md` جوّه الـsnapshot، فكتابة الـdigest هنا بتخلّيه دائري:
الكتابة بتغيّر الـdigest. الـsidecar هو المصدر الوحيد.)
(تحقّق: أرشيف OK → فكّ OK → 43/43 OK / 0 فشل → 45 ملفًا؛ إعادة البناء ⇒ نفس الـdigest.)

---

## OHB2-WP07-NAV-OWNER-ACCEPTANCE-RECORD (2026-11-22 — D-A′ Option A؛ توثيق فقط)

- **Task ID:** `OHB2-WP07-NAV-OWNER-ACCEPTANCE-RECORD-UPDATE`
- **Owner decision:** **Option A — Accept all six NAV items as currently implemented.**
- **Decision date:** **2026-11-22**
- **Scope:** acceptance of the reviewed implementation only; no new implementation, refactoring, or unrelated cleanup.
- **Status:** **`NAV-01..06_OWNER_ACCEPTED`** — وده **مش** `WP-07_COMPLETE` و**مش** `NEW-DEF-03_COMPLETE`.
- **Evidence:**
  - `docs/reviews/OHB2-WP07-NAV-OWNER-DECISION-PACKAGE.md`
  - `docs/reviews/REV-IND-01-WP-07-INDEPENDENT-REVIEW-REPORT.md` — SHA-256 `11f7ff10e59cd964edd1d8007b83eca43f4cd1d30358285d20d7cc136a33da92`
  - اختبارات NAV الحالية في clone نظيف: **51 passed** (`test_wp07_nav01_nav03_nav04_atomic.py`، `test_wp07_nav02_nav05_simple_clear_atomic.py`، `test_wp07_nav06_open_conversation_atomic.py`).
- **Candidate identity:** المراجعة المستقلة غطّت exact candidate `30dfa0d`؛ الـNAV code موجود في `main` الحالي `0774c9c`. التغييرات اللاحقة في `bot/handlers.py` تخص REV-01/file-browser keyboard wiring وليست تغييرًا في منطق NAV الذرّي؛ ملفات اختبار WP-07 لم تتغيّر بعد `30dfa0d`.

### القبول الفردي

| Item | Handler | Owner decision | Scope | Evidence | Limitations / notes |
|---|---|---|---|---|---|
| NAV-01 | `start` | **ACCEPTED** | Reviewed implementation | `test_start_*` cases in `tests/test_wp07_nav01_nav03_nav04_atomic.py` | لا يوجد عيب معروف؛ send failure مغطّى |
| NAV-02 | `show_menu` | **ACCEPTED** | Reviewed implementation | `test_show_menu_*` cases in `tests/test_wp07_nav02_nav05_simple_clear_atomic.py` | `_safe_edit_noop` يعتبر فشل العرض no-op ويسجّل `explicitly_ignored`؛ سلوك WP-02 قائم وموثّق |
| NAV-03 | `list_conversations` | **ACCEPTED** | Reviewed implementation | `test_nav03_*` cases in `tests/test_wp07_nav01_nav03_nav04_atomic.py` | لا يوجد اختبار صريح لفشل عرض Telegram على مسار النجاح؛ الكود الحالي fail-closed |
| NAV-04 | `list_watches` | **ACCEPTED** | Reviewed implementation | `test_list_watches_*` cases in `tests/test_wp07_nav01_nav03_nav04_atomic.py` | لا يوجد اختبار صريح لفشل عرض Telegram؛ الكود الحالي fail-closed |
| NAV-05 | `start_new_chat` | **ACCEPTED** | Reviewed implementation | `test_start_new_chat_*` cases in `tests/test_wp07_nav02_nav05_simple_clear_atomic.py` | لا يوجد اختبار صريح لفشل عرض Telegram؛ الفشل التشغيلي مغطّى |
| NAV-06 | `open_conversation` | **ACCEPTED** | Reviewed implementation | `test_wp07_nav06_open_conversation_atomic.py` (12) | لا يوجد عيب معروف؛ display failure وrollback مغطّيان |

### ما لم يتغيّر

- **A-1..A-5:** القبول السابق محفوظ كما هو؛ لم يُوسَّع إلى مواقع `NEW-DEF-03` غير المقبولة.
- **NEW-DEF-03:** ما زال **جزئيًا**؛ A-1..A-5 + NAV-01..06 مقبولة، لكن **durable-intent paths** المتبقية ما زالت مفتوحة. لا يُعلَن `NEW-DEF-03_COMPLETE`.
- **F-1 Option C:** يحتفظ بحكم `PASS_WITH_NOTES` وملاحظاته.
- **Poller-concurrency Option A review:** يبقى **مؤجّلًا ومنفصلًا**؛ لا يُعلَن مكتملًا.
- **DEF-006 / OD-04:** يبقى مفتوحًا/محجوبًا.
- **DEF-011:** يبقى مفتوحًا (A/C مفتوحان؛ B منفّذ) حسب السجلات القائمة.
- **WP-09 (Python 3.11):** يبقى غير متحقق محليًا.
- **WP-07:** يبقى **مفتوحًا**؛ لا يُعلَن مكتملًا.

### القيود والملاحظات المحفوظة

- المراجعة المستقلة `REV-IND-01` كانت `BLOCKED` بسبب غياب قبول المالك لـNAV؛ هذا القبول يحلّ عائق القبول فقط، ولا يغيّر ملاحظاتها التقنية.
- فجوات اختبار فشل العرض في NAV-03/04/05 تبقى ملاحظات غير حاجزة.
- سياسة `show_menu` الخاصة بفشل العرض تبقى سلوك WP-02 القائم.
- `30dfa0d` commit تجميعي واسع؛ الـNAV ليس في commit مستقل.

### السلامة

- لم يتم تعديل أي كود تطبيق أو اختبار أو dependency أو runtime configuration.
- لم يتم تعديل سجل القبول السابق A-1..A-5؛ تمت إضافة سجل جديد فقط.
- لا stage، ولا commit، ولا push، ولا merge، ولا PR، ولا deployment، ولا Autopush.
- لا اتصالات Telegram أو OpenHands إنتاجية.
- لم يتم اختلاق توقيع أو هوية مالك؛ الأساس هو التفويض الصريح في مهمة `OHB2-WP07-NAV-OWNER-ACCEPTANCE-RECORD-UPDATE`.

---

## OHB2-WP08-OWNER-ACCEPTANCE (2026-11-22 — خمسة بنود فقط؛ توثيق فقط)

- **Task ID:** `OHB2-WP08-OWNER-ACCEPTANCE`
- **Owner decision:** **`ACCEPT_WITH_NOTES`** — قبول صريح للبنود الخمسة المكتملة غير المحجوبة فقط.
- **Decision date:** **2026-11-22**
- **Implementation report:** `docs/reviews/OHB2-WP08-UNBLOCKED-PARITY-HARDENING-IMPLEMENTATION-REPORT.md` — SHA-256 `945c35d66dcd5d1b89f8c579c8ef9ac260183fb5f562f6488635aeba58543e07`
- **Acceptance record:** `docs/audits/OHB2-WP08-OWNER-ACCEPTANCE-RECORD.md`

### النطاق المقبول (خمسة بنود فقط)

1. `docs/ZERO_TOUCH_STARTUP.md` §2.3: `MINI_APP_TRUSTED_PROXIES` و`ATTACHMENT_DOCUMENT_INTAKE_ENABLED`.
2. `tests/test_start_script.py`: حماية تعاقدية لـ`anyio`.
3. `tests/test_doc_code_parity.py`: فحص env ضمن Runbook §3 وفحص schema ضمن §4 مع اتساق القائمة والعدد.
4. `tests/test_doc_code_parity.py` هو الموقع canonical لتكافؤ الوثائق.
5. `README.md`: توضيح `DEFERRED_FEATURES_HIDDEN=False` وسلوكه.

### الحالة والقيود

- **WP-08 ككل يبقى `INCOMPLETE`**؛ هذا القبول **لا** يعني `WP-08_COMPLETE`.
- التنفيذ يبقى **`DONE_WITH_NOTES`**.
- **المجموعة الكاملة لم تُشغّل** في مهمة التنفيذ؛ الاعتماد على 44 اختبارًا مركّزًا + 31 + 62 اختبارًا متأثرًا.
- اختبار `anyio` **تعاقدي/ثابت**، وليس اختبار تثبيت شبكي حي.
- **لا مراجعة مستقلة** ولم يتم ادّعاؤها.
- لا يُغلق أي بند محجوب أو مؤجل بموجب هذا القبول.

### المحجوب/المؤجل الباقي

`OD-01`، `OD-02`، `OD-03`، `OD-04`، WP-04 Part 2 (`/updates_*`)، WP-06 Part 2 / `callback_refs`،
الافتراضي النهائي لـ`ATTACHMENT_DOCUMENT_INTAKE_ENABLED`، توثيق poller النهائي، وMini App freeze
(`docs/MINI_APP.md`، `bot/web/*`، `Config.mini_app_*`). كما تبقى أي بنود WP-08 أخرى خارج النطاق.

### الحفاظ على السجلات

- لم يُعدّل تقرير التنفيذ.
- لم يُعدّل تقرير التدقيق `OHB2-WP08-SCOPE-RECOVERY-AND-STATUS-AUDIT-REPORT.md`؛ حكمه التاريخي `INCOMPLETE`
  وبصمته `0a7322e214326b9078fae827b639c32fd7ac204d3ee3d36de1541273747722e3` محفوظان.
- هذا القسم **append-only**؛ لم تُعد كتابة أي أحكام تاريخية.

### السلامة

- لا تغيير في كود التطبيق أو الاختبارات أو dependencies أو lockfiles أو CI أو Docker أو runtime configuration أو Mini App.
- لا stage، ولا commit، ولا push، ولا PR، ولا merge، ولا deployment، ولا Autopush.
- لا reset/clean/force، ولا حذف واسع، ولا اتصالات إنتاجية.

---

## OHB2-WP01-ATTACHMENT-LIFECYCLE-IMPLEMENTATION (2026-11-22 — تنفيذ معتمد؛ لا commit)

- **Task ID:** `OHB2-WP01-ATTACHMENT-LIFECYCLE-IMPLEMENTATION`
- **Owner decisions:** `OD-01 = Option C` (explicit per-batch terminal clearance; `expired`/`rejected`
  only) and `OD-03 = Option A` (`ATTACHMENT_DOCUMENT_INTAKE_ENABLED=False` by default).
- **Decision record:** `docs/decisions/OHB2-WP01-OD01-OD03-OWNER-DECISION-RECORD.md`
- **Authorization:** explicit owner task authorization; this is implementation authorization, not
  WP-01 closure or independent review.
- **Mandatory inventory:** completed read-only before edits; no irreversible cleanup authorized.
- **Acceptance criteria:**
  1. New installs default to disabled document intake; explicit `=1` remains opt-in.
  2. Terminal clearance is explicit, per-batch, durable, idempotent, and limited to verified
     `expired`/`rejected`.
  3. `delivered`, `failed`, `TERMINAL_ASSOCIATED`, `TERMINAL_UNPROVEN`, unknown, unresolved, live,
     expired-pending, corrupt, and ambiguous states remain fail-closed.
  4. `/cancel` does not silently clear terminal blocks; active-batch cancellation does not delete
     files or records.
  5. Attachment messaging is truthful and policy-aware.
  6. No Mini App, dependency, CI, concurrency, or unrelated work-package change.
- **Status at start:** implementation not complete; tests not yet run in this environment.
- **Safety:** no stage/commit/push/PR/merge/deploy/Autopush; no fetch/pull; preserve all pre-existing
  changes.

### Completion — 2026-11-22

- **Status:** implementation complete for the authorized WP-01 scope; **not** WP-01 closure and **not**
  an independent review.
- **OD-03:** `Config.attachment_document_intake_enabled` and `load_config` now default to `False`;
  `ATTACHMENT_DOCUMENT_INTAKE_ENABLED=1` is the explicit opt-in. Env/docs updated.
- **OD-01 Option C:** added durable per-batch clearance in `settings` (owner-scoped, `expired`/`rejected`
  only), transactionally with the durable update outcome. Classification ignores only explicitly cleared
  clearable terminal batches; `delivered`/`failed` and `TERMINAL_ASSOCIATED` stay fail-closed.
- **Commands:** `/attachments` (owner-scoped metadata) and `/attachments_clear <batch_id> confirm`.
- **`/cancel`:** intentionally unchanged; active-batch abandonment remains BLOCKED because marking a
  batch terminal would let the existing reaper unlink files (no irreversible cleanup authorization).
- **Tests:** new `tests/test_wp01_attachment_lifecycle.py` (28 cases), plus updated intake/lifecycle
  expectations for the new default and truthful messages.
- **Verification:** full suite `3545 passed`; focused `101 passed`; pyflakes 0; bandit High 0;
  pip-audit clean; Node `280 passed`; `git diff --check` clean.
- **Safety:** no commit/stage/push/PR/merge/deploy/Autopush; pre-existing workspace changes preserved.

---

## OHB2-WP01-STAGE1-SAFE-ACTIVE-BATCH-CANCELLATION-IMPLEMENTATION (2026-11-21)

### Goal
تنفيذ **Stage 1** المعتمد صراحةً من المالك: إلغاء آمن لدفعة مرفقات **واحدة مملوكة** حالتها
`pending` فقط، بحالة `cancelled` دائمة، مع حماية مسارات التخزين والكنس من سباقات الإلغاء،
و**الحفاظ الكامل** على كل ملف/صف/دليل هوية موجود. **خارج النطاق:** Stage 2، Mini App/outbox،
تغييرات CI/سياسة التزامن، DEF-011-A/C، D6.

### Acceptance criteria
1. `/attachments_cancel <batch_id> confirm` يلغي دفعة `pending` مملوكة فقط، ويرفض غير المملوكة/غير المؤهّلة.
2. الحالة `cancelled` دائمة/متسقة، وإعادة المحاولة/التحديث المكرّر آمنان.
3. لا حذف/نقل/تعديل لأي ملف أو صف أو دليل هوية، ولا مسح لـ route/user_state.
4. الكنس لا يمس الدفعات الملغاة؛ ولا يعلن العنصر `reaped` لو الدفعة الأب `cancelled`.
5. مسارا التخزين `store_async` و`store()` لا يكتبان/يثبّتان بيانات في دفعة ملغاة، وسباقات الإلغاء مغطاة باختبارات حتمية.
6. البوابة كاملة خضراء (pytest/node/pyflakes/bandit High 0)، بلا commit/push/PR/نشر/Autopush.

### Done
- `bot/db.py`: أُضيفت `ATTACHMENT_BATCH_CANCELLED` إلى مجموعة الحالات، `AttachmentRoutingState.CANCELLED`،
  CAS `try_transition_attachment_batch_status`, `cancel_pending_attachment_batch` (BEGIN IMMEDIATE + owner scope +
  update_id idempotency)، إدراج عنصر append مشروط بـ`pending`/owner/conversation، وحارس `cancelled` في
  `mark_attachment_item_reaped`.
- `bot/attachments.py`: `StagingStore.cancellation_guard` (يقفل `_sync_lock` + `_accept_lock`)، حماية `store()`
  المتزامن، رفض `_store_prepare` للدفعة الملغاة، CAS للانتهاء، رفض قبول الملف عند سباق الحالة، واستبعاد
  `cancelled` من الكنس مع حارس مزدوج في `_plan_batch`.
- `bot/handlers.py` + `bot/app.py`: أمر `/attachments_cancel` (تأكيد صريح، رسائل صادقة، owner-scoped)،
  معالجة `CANCELLED` في توجيه النصّ كغير حاجب، ورسالة سباق التخزين.
- `tests/test_wp01_stage1_cancellation.py`: 39 اختبارًا يغطي العقد، الملكية، الحالات غير المؤهّلة، التكرار،
  فشل القاعدة/rollback، إعادة الفتح، سباقات الإلغاء المتزامنة، `store_async`/`store()`، الكنس، والـhandler.
- تحديث `docs/OPERATIONS_RUNBOOK.md` بالأمر الجديد، وتحديث عدّاد `to_thread` في إشعارَي F-03
  (`6` occurrences) واختبارات parity المقابلة.

### Verification
- `python -m pytest -q tests/test_wp01_stage1_cancellation.py` ⇒ **39 passed**.
- الاختبارات ذات الصلة (attachments/reaper/app/handlers/Mini App + parity) ⇒ **518 passed**.
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit **0**.
- `git diff --check` ⇒ exit **0**.
- Full suite (بعد تحديث parity): **3584 passed / 0 failed**، node **280/0**، pyflakes **0**، bandit High **0**،
  pip-audit **clean**، `git diff --check` **0**. التفاصيل في
  `docs/reviews/OHB2-WP01-STAGE1-CANCELLATION-IMPLEMENTATION-REPORT.md`.

### Next
- لا شيء مطلوب داخل Stage 1. أي عمل لاحق (مثل Stage 2) يحتاج قرارًا/تفويضًا منفصلًا.
- أي بند غير محسوم (مثل Stage 2) يظل خارج النطاق ومُسجَّلًا، بلا ادّعاء تنفيذ.

---

## OHB2-PERSISTENT-READY-STATE-AND-STICKY-CONVERSATION-ROUTING (2026-11-21)

### Status
DONE — implementation and local verification. No commit/push/PR/merge/deploy/Autopush.

### Goal / acceptance
- Remove the 10-minute route inactivity cutoff.
- Route eligible ordinary text and prompts to the persisted
  `last_accessed_conversation:<telegram_id>` target across inactivity/restart.
- Opening/selecting B changes the target; sending does not.
- No fallback/auto-creation for missing targets; confirmed unavailable targets are
  handled truthfully; transient errors preserve the target.
- Preserve `/start`, `/chat`, outbox, grouping, confirmation/cleanup, and Mini App.

### Done
- `bot/db.py`: route no longer expires in `take_awaiting`; `AWAITING_TTL` retained for
  one-shot states; added `routing_paused:<telegram_id>` settings helpers; opening/selecting
  clears the pause atomically with the saved target.
- `bot/handlers.py`: `handle_text` resolves the persisted target as authoritative; removed
  route TTL cutoff; expired `reply` falls back to persisted target; no-target Arabic reply;
  `/start` resumes routing; `/cancel` pauses it; UI hint updated.
- `bot/outbox.py`: targeted confirmed-missing handling (empty result/404/410) only for the
  saved target; transient errors keep target/retry behavior.
- Tests: `tests/test_persistent_ready_sticky_routing.py` (28 cases), plus updated old
  expiry/UI assertions.

### Verification
- `python -m pytest -q` => **3688 passed / 0 failed**.
- New module => **28 passed**; focused routing suite => **290 passed**.
- Outbox/delivery batch => **255 passed**.
- pyflakes **0**; bandit High **0**; Node **280/0**; pip-audit clean; `git diff --check` **0**.
- Full report:
  `docs/reviews/OHB2-PERSISTENT-READY-STATE-AND-STICKY-CONVERSATION-ROUTING-IMPLEMENTATION-REPORT.md`.

---

## OHB2-DEF011-REVIEW-REMEDIATION-AND-RECENT-TELEGRAM-FEATURES-FIX (2026-11-22)

### Status
PARTIAL / INDEPENDENCE_NOT_ESTABLISHED for the final review gate. Implementation and local
verification are green; no commit/push/PR/merge/deploy/Autopush.

### Done
- F-01: `/chat` terminal rejection clears `last_accessed` + matching `awaiting` atomically and
  records the outcome; process-restart test added.
- F-02: immediate reply is an explicit queue acknowledgement (`تم حفظ طلبك، ولسه هيتبعت`) and its
  Telegram message ID is persisted in `outbox.ack_message_ids`.
- F-03/F-09: proposal/batch notices and the F-03 implementation report now record `DEF-011-C` as
  IMPLEMENTED (local-only copy), `DEF-011-A` as NOT IMPLEMENTED, and `DEF-011` open.
- F-04/F-05: sandbox-resume 404 is transient; empty metadata is ambiguous (retry, no target clear);
  only conversation-metadata 404/410 is confirmed missing.
- F-06: `/cancel` clears awaiting + records outcome + pauses routing in one transaction.
- F-07: outbox insertion verifies the routing target at the acceptance boundary (CAS); a changed
  selection is rejected without an outbox row or success ack.
- F-08: expired `reply` is consumed when routing continues and rejected when routing is paused.
- Prompt cleanup: durable `cleanup_state`/`cleanup_next_at`/`cleanup_confirmation_message_id` in
  `outbox`; originals + acks deleted at T+5, confirmation at T+10; retries persisted; restart resumes;
  missing IDs are never guessed.
- New tests: `tests/test_def011_review_remediation.py`, `tests/test_telegram_prompt_cleanup_durable.py`;
  updated routing/cleanup/parity tests.

### Verification
- `python -m pytest -q` => 3714 passed / 0 failed.
- Node 280/0; pyflakes 0; bandit High 0; pip-audit clean.
- F-03 parity 15/15; five mutation checks caught on a scratch copy.
- Full independent review NOT established; see
  `docs/reviews/OHB2-WP07-DEF011-F03-GENUINELY-INDEPENDENT-REVIEW-REPORT.md` §12.

### Next
- Run a genuinely separate reviewer session/clone for the current tree.
- Follow up the still-stale `OHB2-WP07-BATCH04-DEF011-F01-IMPLEMENTATION-REPORT.md` C status and
  the proposal diagnosis-hash drift.

---

# PROGRESS — OHB2-NEW03-UNAVAILABLE-SELECTION-ATOMICITY (2026-11-22)

## Goal
مسح حالة التوجيه عند اكتشاف هدف غير متاح/محذوف داخل معاملة SQLite واحدة، بدون
حالة جزئية أو إعلان نجاح كاذب.

## Baseline
- `main` عند `de17463` وكان clean.
- NEW-04 كان **مُدمجًا ومدفوعًا مسبقًا** (`0769234`/`de17463`)، لا توجد تغييرات
  uncommitted خاصة به في بداية المهمة.
- الفرع: `agent/ohb2-new03-unavailable-selection-atomicity`.

## Done
- `bot/db.py`: `Database.clear_unavailable_selection()` بمعاملة `BEGIN IMMEDIATE`
  ومسح شرطي لـ`last_accessed` و`awaiting` مع rollback كامل.
- `bot/outbox.py`: `_clear_unavailable_selection()` ترجع نجاح الـcommit فقط،
  وإشعار الهدف غير المتاح لا يُرسل عند فشل المعاملة.
- `bot/handlers.py`: مسار الحذف المؤكّد في `_send_prompt()` يستخدم نفس المعاملة.
- `tests/test_new03_unavailable_selection_atomicity.py`: 15 اختبارًا للنجاح والفشل
  والـrollback والسباقات والحالة الأحدث.

## Verification
- Focused NEW-03 + routing/NEW-01/NEW-02/NEW-04/outbox/handlers/F-1: **334 passed**.
- Full Python: **3769 passed**, 0 failed.
- Node: **280 pass / 0 fail**.
- `pyflakes=0`؛ `bandit` High **0**؛ `pip_audit` clean؛ `compileall` و`git diff --check` = 0.

## Status
- **INDEPENDENT REVIEW NOT PERFORMED** (لا توجد جلسة مراجع منفصلة متاحة).
- تم دمج NEW-03 في `main` ومزامنته مع GitHub `main` (exact sync)؛ لا PR/merge/deploy/Autopush.

---

# PROGRESS — OHB2-NEW03-PROGRESS-RECORD-UPDATE (2026-11-23)

## Scope
تحديث توثيقي فقط لسجل NEW-03 وحالة القبول؛ السجلات التاريخية أعلاه محفوظة كما هي.
لا تغييرات في production code أو tests أو Mini App أو القرارات المعمارية.

## Audited baseline
- الفرع: `main`.
- HEAD = `main` = `origin/main` = GitHub `main` = `302e583598af749182a01cb07d09a132d7e305c2`.
- Tree: `ba86aa97da4d122c451b112bd90ae00603aaf02a`.
- Working tree كان **clean** أثناء التدقيق.
- commit تنفيذ NEW-03: `7d91f683047ae8bac8bb2000e90dab38532ef1ba`.
- `git diff --stat 7d91f68..302e583 -- bot` أعاد فراغًا: كود `bot/` لم يتغيّر بين التنفيذ والـmain المدقّق.
- `302e583` أضاف اختبارات F1/F2 وتقارير الأدلة/المراجعة فقط.

## F1/F2 test coverage
- `test_clear_unavailable_selection_holds_begin_immediate_write_lock`
- `test_handler_cleanup_failure_logs_and_preserves_routing`

Latest verified results:
- Full Python: **3771 passed**, 0 failed, 74 warnings.
- NEW-03 focused (15 existing + 2 F1/F2): **17 passed**.
- Parity (`tests/test_doc_code_parity.py`): **15 passed**.
- Node: **280 passed**, 0 failed.
- `pyflakes`: **0**.
- `bandit` High: **0**.
- `pip-audit`: **clean**.
- Both expected mutation failures were reproduced in isolated temporary copies:
  F1 (`BEGIN IMMEDIATE` → `BEGIN`) failed at the lock assertion; F2 (removed
  `try/except`) failed with the injected `sqlite3.OperationalError` propagating.

## S02 evidence limitation
- A previous Notion record describes S02 as a technically successful review in a
  separate OpenHands conversation.
- The latest acceptance audit could not locate the S02 report as a local repository
  or workspace artifact.
- Reviewer identity/model/host distinction remains unverified.
- S02 is **not** described as a third-party review.
- The additional S02 mutations are **not** claimed as independently reproduced in
  the latest audit.

## NEW-03 acceptance status
**`ELIGIBLE_FOR_OWNER_ACCEPTANCE_WITH_NOTES`**

This is a technical readiness recommendation only. It is **not** owner acceptance,
final closure, or release approval.

## DEF-011 status
- F-03 is considered closed under the documented interpretation of F-03 as the
  DEF-011 documentation/legacy-acceptance-text issue.
- `DEF-011` as a whole remains **OPEN**.
- `DEF-011-A` remains **unimplemented**.
- `D6` remains **deferred**.
- Closing F-03 does **not** close DEF-011.

## NEW-04
- Independent review remains **deferred**; NEW-04 was not reactivated or changed.

## Safety
- لا commit/push/PR/merge/deploy/Autopush في هذه المهمة.
- لم يتم تعديل Notion.

---

# PROGRESS — OHB2-A4-F5-EXPIRATION-BOUNDARY-ATOMIC-ACCEPTANCE-AND-FINALIZATION (2026-11-23)

## Status
**`IMPLEMENTED_PENDING_INDEPENDENT_REVIEW`** — لم يتم إغلاق A4-F5 ولم يتم commit/push/PR/merge/deploy/Autopush.

## Approved contract
- Live: `now < T0 + 15m`.
- Expired: `now >= T0 + 15m`؛ الحدّ بالظبط **منتهٍ**.
- Mini App: **FROZEN** — لم يُعدّل أي مصدر/اختبار/أصل/إعداد/ملف واجهة.

## Baseline
- Branch `main`; HEAD `2d528633a86472a6a502d7dca5b69ae9f10359ab`;
  tree `90b62951e53156ac55cffca2f471a0690f21b3d0`.
- Working tree قبل التعديل: clean. لم توجد تغييرات سابقة متعارضة أو ملفات untracked
  تخص المستخدم؛ تم الحفاظ على ignored state كما هو.
- لا fetch/pull؛ الاعتماد على الحالة المحلية المتاحة فقط.

## Implementation
- `bot/attachments.py::batch_is_expired`: صار `now >= deadline` (كان `>`).
- `bot/attachments.py::StagingStore`:
  - `clock` اختياري لفحص المهلة في `_store_prepare` و`_store_finalize`؛
    الإنتاج يمرّر `datetime.now(timezone.utc)` من `bot/handlers.py::_attachment_service`.
  - `_store_prepare` يرفض `pending` منتهيًا قبل أي item/بايت.
  - `_store_finalize` يمرّر وقت finalize إلى CAS القاعدة.
- `bot/db.py::accept_attachment_item`: داخل `BEGIN IMMEDIATE` يعيد قراءة الدفعة ويتحقق
  من owner/conversation/status و`now < deadline` قبل الـINSERT؛ خسارة السباق ترفع
  `AttachmentBatchStateChanged` (الخدمة ترجع `REJECTED_BATCH` بلا عنصر/بايتات).
- `bot/db.py::try_mark_attachment_item_stored`: أضيف `now` اختياري؛ عند تمريره يفحص
  المهلة داخل نفس معاملة `BEGIN IMMEDIATE` قبل CAS `pending -> stored`، مستقلًّا عن
  تشغيل الـreaper. `now=None` يبقي واجهة المسارات المباشرة القديمة.
- فشل finalization يتبع السلوك القائم: `DB_FAILED`، حذف الملف المملوك فقط عبر
  `_safe_unlink`، والعنصر يبقى `pending`/حالته القائمة؛ لا rollback للـfilesystem ولا
  حذف واسع/تخميني.
- لم تتغير أقفال `_accept_lock`/`_sync_lock`/F-02 worker-start gate.

## Tests
- New `tests/test_a4_f5_expiration_boundary.py` — 17 tests:
  boundary/classification، atomic acceptance، stale classification، reaper/cancel/intent
  races، slow prepare/finalize، duplicate، A2/A4 agreement، A3 exact intent.
- Updated `tests/test_attachment_batch_lifecycle_a2.py::test_batch_is_expired_boundaries`
  ليعتبر الحدّ منتهيًا.
- Executed:
  - New file: **17 passed**.
  - Focused A2/A3/A4/F-02/storage suites: **613 passed**.
  - Full Python: **3788 passed**, 0 failed, 74 warnings.
  - Node: **280 passed**, 0 failed.
  - `pyflakes`: 0.
  - `bandit` High: 0 (Low 5 / Medium 19 / High 0).
  - `pip-audit`: no known vulnerabilities.
  - `compileall`: 0؛ `git diff --check`: 0.

## Residual limitations
- `StagingStore` المباشر بدون `clock` يحافظ على سلوك legacy (لا فحص مهلة)؛ المسار
  الإنتاجي `_attachment_service` يمرّر clock. أي مستدعٍ مباشر جديد يجب أن يمرّر clock.
- Mini App بقي على `now > deadline` حسب التجميد؛ لم يُحاول توحيده هنا.
- لم تُجرَ مراجعة مستقلة؛ الحالة `IMPLEMENTED_PENDING_INDEPENDENT_REVIEW`.

---

# PROGRESS — OHB2-A4-F5-FINDING-1-FAIL-SAFE-UTC-DEFAULTS (2026-11-21)

## Status
**`IMPLEMENTED_PENDING_INDEPENDENT_REVIEW`** — لم يتم commit/push/PR/merge/deploy/Autopush.

## Approved contract
- Live iff `now < T0 + 15m`; expired iff `now >= T0 + 15m`; exact deadline expired.
- `StagingStore` uses real UTC at invocation when no clock is supplied.
- `try_mark_attachment_item_stored(now=None)` uses real UTC after `BEGIN IMMEDIATE`.
- Explicit clock/`now` injection remains supported for deterministic tests.
- Mini App product files remain FROZEN.

## Baseline
- Branch `main`; HEAD `2d528633a86472a6a502d7dca5b69ae9f10359ab`;
  tree `90b62951e53156ac55cffca2f471a0690f21b3d0`; `main = origin/main`.
- Pre-existing A4-F5 working-tree changes and the untracked A4-F5 test file were
  preserved and extended; no reset/clean/force operation was used.

## Implementation
- `bot/attachments.py::StagingStore.__init__`: `clock=None` now installs
  `lambda: datetime.now(timezone.utc)`; explicit clocks are preserved.
- `StagingStore._deadline_now()` is always configured; prepare and finalize use it.
- `bot/db.py::try_mark_attachment_item_stored`: when `now=None`, the real UTC
  timestamp is read **after** `BEGIN IMMEDIATE` and before the deadline/CAS check;
  explicit `now` remains deterministic. The atomic item/parent/status/deadline
  predicates are unchanged.
- Production `_attachment_service` still injects its explicit UTC clock.

## Tests
- New FINDING-1 regression coverage in
  `tests/test_a4_f5_expiration_boundary.py` (7 added tests): invocation-time default,
  explicit clock, direct default rejection/live acceptance, `now=None` rejection/live
  acceptance, and explicit-now determinism.
- Existing test helpers that intentionally use fixed historical `T0` now pass an
  explicit deterministic clock. One Mini App **test fixture** was adapted to inject
  a clock when it deliberately builds an expired web-layer fixture; no `bot/web/`
  product file was changed.

## Verification
- A4-F5: **24 passed** (baseline 17 + 7).
- Focused attachment/storage/F-02 suites: **620 passed** (baseline 613 + 7).
- Full Python: **3795 passed, 0 failed, 74 warnings** (baseline 3788 + 7).
- Node: **280 passed**.
- `pyflakes`: 0; `bandit` High: 0; `pip-audit`: no known vulnerabilities.
- `compileall`: 0; `git diff --check`: 0.

## Residual limitations
- Mini App `bot/web/services.py` still uses `now > deadline`; FROZEN and outside this task.
- No independent review was performed in this session; later review required.
---

# PROGRESS — OHB2-R7-REMEDIATION-AND-LOCAL-VERIFICATION (2026-11-25)

## Status
**`R7_REMEDIATION_VERIFIED_WITH_NOTES`** — local remediation and local verification only.
Not live R7 validation, not independent review, not a live PASS.

## Baseline / Git state
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; HEAD tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`.
- 12 modified tracked files; R1–R7 implementation and review reports remain untracked.
- Preserved `.openhands/`, historical reports, `bun.lock`, and unrelated files.
- No commit/push/PR/merge/deploy/release; no destructive Git operation.

## Implemented
- **F-01 (FIXED_AND_TESTED):** `bot/review/ci_contract.py` derives expected jobs only
  from `.github/workflows/ci.yml` and `.github/workflows/verify.yml`.
  `ReviewEvidence.from_raw_diff` now defaults `ci_jobs_complete=False` unless the
  collector supplies the contract result; `evaluate_verdict` blocks with
  `R4-CI-03` (`ci_jobs_incomplete_or_unverified`). Unknown workflows, missing jobs,
  empty jobs, failed/cancelled jobs, duplicate jobs, other-run jobs, other-SHA
  evidence, and retrieval/pagination failures cannot reach PASS.
- **F-02 (FIXED_AND_TESTED):** `ReviewRunner._verify_provider_binding` runs before
  collection/provider calls and checks provider, API base, model, fingerprint, exact
  snapshot id, and adapter binding. Missing/mismatched bindings fail closed without
  exposing the API key; the immutable snapshot is never mutated.
- **F-03 (FIXED_AND_TESTED):** `GitHubEvidenceCollector.collect` calls
  `verify_branch_sha` before and after all reads; branch movement, missing SHA,
  malformed SHA, compare/run mismatch, and GitHub verification failure are explicit.
- **F-05 (FIXED_AND_TESTED):** `docs/OPERATIONS_RUNBOOK.md` distinguishes configuration
  existence, feature eligibility, worker activation, and external execution; the R5
  worker remains inactive.
- **Missing coverage B–E:** `tests/test_review_recovery_failures.py` covers DB lock/write
  failure, report generation/save failure, outbox insertion failure, and branch-movement
  integration; incomplete-CI cases are in `tests/test_review_ci_jobs.py`.
- **B01:** `docs/reviews/OHB2-R7-B01-CONVERSATION-PR-SHA-DECISION-20261125.md` —
  `R7_B01_OWNER_DECISION_REQUIRED` (Option A verified resolver, Option B explicit
  canary, Option C trailer convention not recommended).
- **B02:** activation boundary documented; no startup wiring or worker activation added.
- **B03:** blocked on external provider/disposable-repository/Telegram resources.

## Verification
- F-01: 15 passed; F-02: 11 passed; F-03: 8 passed; recovery coverage: 6 passed.
- All review-focused tests: 398 passed.
- Full Python suite: 4222 passed, 0 failed, 74 warnings.
- Node suite: 280 pass, 0 fail.
- pyflakes: 0; compileall: 0 errors.
- Bandit (`-lll -s B613`): High 0 (Low 7, Medium 20).
- pip-audit: no known vulnerabilities.
- `git diff --check`: clean.
- Python 3.13.15 / pytest 9.0.3 / Node 24.22.2. Python 3.11 and remote CI not verified.

## Reports
- `docs/reviews/OHB2-R7-REMEDIATION-REPORT-20261125.md`
- `docs/reviews/OHB2-R7-AUTHOR-SELF-REVIEW-20261125.md`
- `docs/reviews/OHB2-R7-B01-CONVERSATION-PR-SHA-DECISION-20261125.md`

## Residual / safety
- R7 live validation not complete; independent review deferred; R8 not started.
- No OpenHands/GitHub/provider/Telegram call; no workflow dispatch; no worker activation;
  no production DB access; no publication; no secrets in reports.
- Autopush remains disabled/inactive.

---

# PROGRESS — OHB2-R7-B01-VERIFIED-RESOLVER-DESIGN-AND-LOCAL-IMPLEMENTATION (2026-11-25)

## Status
**`R7_B01_OWNER_DECISION_REQUIRED`** — safe local verifier components implemented and
locally tested; the trusted conversation→repository and PR-candidate sources remain an
owner decision. Not live conversation-to-PR resolution, not independent review, not a
live PASS.

## Baseline / Git state
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; HEAD tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked files; 12 modified tracked;
  52 untracked entries.
- Preserved `.openhands/`, historical reports, `bun.lock`, unrelated files.
- No commit/push/PR/merge/deploy/release; no destructive Git operation.

## Implemented
- `bot/review/github.py`: read-only `get_repository()` and `get_pull_request()`;
  `RepositoryIdentity`/`PullRequestIdentity`; strict parsers for IDs, names, refs,
  base/head repos, open/merged state, and exact SHAs.
- `bot/review/resolver.py`: `ConversationMembershipResolver` verifies an explicit
  `ConversationRepositoryLink` claim and explicit PR numbers through GitHub; checks
  watched/chat authorization, immutable repository ID/name, PR base/head/no-fork,
  open/non-merged, branch SHA before/after reads, PR re-read, and compare/merge-base.
  `reserve_resolved_memberships` validates provenance then delegates to the existing
  atomic `Database.reserve_conversation_review`.
- No automatic conversation→repository source, no PR discovery, no worker activation,
  no startup wiring, no schema change.
- `docs/OPERATIONS_RUNBOOK.md` §11 documents the trust chain, untrusted metadata,
  failure/retry behavior, fork/rename policy, membership immutability, and why
  `REVIEW_ENABLED=1` does not activate the worker.
- Reports added:
  `docs/reviews/OHB2-R7-B01-VERIFIED-RESOLVER-REPORT-20261125.md`,
  `docs/reviews/OHB2-R7-B01-AUTHOR-SELF-REVIEW-20261125.md`,
  `docs/reviews/OHB2-R7-B01-OWNER-DECISIONS-20261125.md`.

## Verification
- Resolver: 32 passed.
- Membership/immutability: 23 passed.
- R5 lifecycle: 30 passed.
- R3 branch/SHA: 8 passed.
- F-01 CI completeness: 15 passed.
- F-02 ProviderBinding: 11 passed.
- Recovery: 6 passed.
- Collector: 3 passed.
- Worker integration: 1 passed.
- R6 report: 11 passed.
- R6 delivery: 8 passed.
- All review-focused: 430 passed.
- Full Python suite: 4254 passed, 0 failed, 74 warnings, 307.85s.
- Node: 280 pass, 0 fail.
- pyflakes: 0; compileall: 0 errors.
- Bandit (`-lll -s B613`): High 0 (Low 7, Medium 20).
- pip-audit: no known vulnerabilities.
- `git diff --check`: clean.
- Python 3.13.15 / pytest 9.0.3 / Node 24.22.2; Python 3.11 and remote CI not verified.

## Owner decisions / blockers
- Conversation→repository source, PR-candidate source, authorization source, provenance
  persistence, rename/fork policy, worker activation, live validation resources, and
  independent review remain explicit decisions in
  `docs/reviews/OHB2-R7-B01-OWNER-DECISIONS-20261125.md`.
- R7-B02 worker activation deferred; R7-B03 live resources blocked; independent review
  deferred; R8 not started; R1–R7 changes uncommitted.

## Safety
- No OpenHands/GitHub/provider/Telegram call, workflow dispatch, external data
  transmission, worker activation, production DB access, or publication.
- Autopush remains disabled/inactive.

---

# PROGRESS — OHB2-R7-B01-OWNER-DECISION-ANALYSIS (2026-11-25)

## Status
**`D-01 = OWNER_DECISION_REQUIRED`; `D-02 = OWNER_DECISION_REQUIRED`.**
Analysis-only. No implementation, no schema change, no resolver change, no live operation,
no worker activation, no publication. R7 live validation and R8 not started.

## Baseline / final Git state
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; HEAD tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked files; 12 modified tracked;
  52 untracked entries at analysis start.
- Added `docs/reviews/OHB2-R7-B01-OWNER-DECISION-ANALYSIS-20261125.md`; appended this
  entry. No source/schema/test/config changes. No commit/push/PR/merge/deploy/release.

## Evidence-backed findings
- D-01: no existing source is authenticated, immutable, and stable for all conversations.
  OpenHands `selected_repository` is user-supplied/mutable; local `creation_jobs.repo` is
  durable but owner-supplied, name-only, and only for bot-created chats; `watched.chat_id`
  has no repository; prior review rows are historical. Explicit owner mapping is not
  implemented. Recommended canary candidate only: local creation context (bot-created
  chats) with GitHub numeric-ID verification; not an authority claim.
- D-02: no automatic PR discovery exists. OpenHands `pr_number` is documented but
  population is unverified (bot never sends it; all 20 observed org conversations had
  `pr_number=[]`); display helper only. GitHub client has `get_pull_request` but no
  PR list/search. No local table stores a conversation→PR candidate. Explicit owner list
  is safe for a canary only, not discovery.
- Schema: reading candidates needs no change; durable stable repository ID/provenance or
  persisted PR candidates needs an additive migration. None was made.
- Conversation-wide scope and immutable memberships unchanged.

## Verification / scope
- No code, schema, resolver, test, or config changes.
- No tests run (analysis-only; no behavior changed).
- No OpenHands/GitHub/provider/Telegram call, workflow dispatch, external transmission,
  worker activation, commit, push, PR, merge, deployment, or release.
- Report: `docs/reviews/OHB2-R7-B01-OWNER-DECISION-ANALYSIS-20261125.md`.

---

# PROGRESS — OHB2-R7-CANARY-LINKAGE-IMPLEMENTATION-AND-LOCAL-VERIFICATION (2026-11-25)

## Status
**`R7_CANARY_LINKAGE_OWNER_DECISION_REQUIRED`.**
Owner-decision gate applied: no explicit D-01/D-02 approval found, so no linkage
implementation, resolver change, schema change, test creation, worker activation, or
live operation was performed. R7 live validation and R8 not started.

## Baseline / final Git state
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; HEAD tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked files; 12 modified tracked;
  53 untracked entries at start.
- Added:
  `docs/reviews/OHB2-R7-CANARY-LINKAGE-IMPLEMENTATION-REPORT-20261125.md`,
  `docs/reviews/OHB2-R7-CANARY-LINKAGE-AUTHOR-SELF-REVIEW-20261125.md`,
  `docs/reviews/OHB2-R7-CANARY-LINKAGE-OWNER-DECISION-REQUEST-20261125.md`.
- No source/schema/test/config changes. No commit/push/PR/merge/deploy/release.

## Gate / design
- Searched owner records: D-01 and D-02 remain `OWNER_DECISION_REQUIRED`; no
  `D-01: B` / `D-02: explicit-list` approval exists.
- Produced implementation-ready design for:
  - D-01 B: `creation_jobs.repo` + exact `conversation_id`, one `done` owner row,
    strict `owner/repo`, OpenHands `selected_repository` equality, GitHub numeric-ID/full-
    name verification; bot-created conversations only; no fallback.
  - D-02 B: explicit owner-supplied unique positive PR list, verified by existing
    resolver; no OpenHands `pr_number`, no branch/URL inference, no GitHub discovery.
- Documented same-name delete/recreate limitation: no stored numeric ID at creation;
  durable identity would need a separate additive-schema decision.

## R7 remediation verified
- F-01 CI completeness: 15 tests pass.
- F-02 ProviderBinding: 11 tests pass.
- F-03 branch/SHA: 8 tests pass.
- DB lock/write, report generation/save, outbox insertion, branch-movement recovery:
  6 tests pass.
- No locally actionable defect found within this no-implementation scope.

## Verification / scope
- Existing review-focused tests: **430 passed** (resolver 32, membership 23, lifecycle
  30, branch/SHA 8, CI 15, provider 11, recovery 6, collector 3, report 11, delivery 8,
  worker integration 1).
- Full Python/Node/security suites not run: no implementation authorized.
- No OpenHands/GitHub/provider/Telegram call, workflow dispatch, external transmission,
  worker activation, commit, push, PR, merge, deployment, or release.
- Reports: `docs/reviews/OHB2-R7-CANARY-LINKAGE-*-20261125.md`.

---

# PROGRESS — OHB2-R7-CANARY-LINKAGE-D01B-D02-EXPLICIT-LIST (2026-11-25)

## Status
**`R7_CANARY_LINKAGE_IMPLEMENTED_AND_VERIFIED_WITH_NOTES`.**
D-01 B and D-02 Explicit-list implemented locally, canary-limited. No worker
activation, live call, schema change, or publication.

## Baseline / final Git state
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; HEAD tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked; 12 modified tracked at
  start. No commit/push/PR/merge/deploy/release.
- Added `bot/review/canary_linkage.py`,
  `tests/test_review_canary_linkage.py`.
- Changed `bot/db.py` (read-only `list_done_creation_jobs_for_conversation`),
  `bot/review/__init__.py` (docstring), `docs/OPERATIONS_RUNBOOK.md`.
- No schema/migration/table/index/trigger change.

## Implementation
- D-01 B: exact `conversation_id` + one `done` `creation_jobs` row, owner `chat_id`,
  strict `owner/repo`, OpenHands `selected_repository` equality check, GitHub numeric
  ID + canonical full-name verification, no fallback. Same-name delete/recreate remains
  indistinguishable without a stored numeric ID (D-04).
- D-02 Explicit-list: owner-only `CanaryLinkageService`, non-empty unique positive
  integer list, max 20, existing resolver verifies repository/PR/head/branch/SHA,
  existing `reserve_resolved_memberships` persists one immutable conversation-wide
  cycle. No PR discovery, no first-PR selection, no partial list.
- No resolver change; no `bot/app.py` wiring; no ReviewWorker/Runner activation.

## Verification
- New canary suite: 42 passed.
- Resolver + canary + lifecycle + membership: 124 passed.
- Review-focused: 472 passed.
- Full Python: 4296 passed, 74 warnings, 297.56s.
- Node: 280 pass, 0 fail.
- pyflakes: 0; compileall: 0 errors.
- Bandit (`-lll -s B613`): High 0 (Low 7, Medium 20).
- pip-audit: no known vulnerabilities.
- `git diff --check`: clean.
- Python 3.13.15 / pytest 9.0.3 / Node 24.22.2; Python 3.11 and remote CI not verified.

## Remaining
- D-03 broader authorization source, D-04 durable provenance, D-05 rename/transfer,
  D-06 fork, D-07 worker activation, D-08 live resources, D-09 independent review/R8.
- No live OpenHands/GitHub/provider/Telegram validation; no independent review.

## Reports
- `docs/reviews/OHB2-R7-CANARY-LINKAGE-IMPLEMENTATION-REPORT-20261125.md`
- `docs/reviews/OHB2-R7-CANARY-LINKAGE-AUTHOR-SELF-REVIEW-20261125.md`
- Prior owner-required reports archived with `OWNER-DECISION-REQUIRED` names.

---

# PROGRESS — OHB2-R7-PHASE-B-AUTHORIZATION-AND-ACTIVATION-READINESS (2026-11-25)

## Status
**`R7_PHASE_B_READINESS_PARTIALLY_VERIFIED`.**
Preparation only. No live R7 validation, worker activation, external call, or publication.

## Baseline / final Git
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked; 12 modified tracked;
  untracked 59 -> 64. No commit/push/PR/merge/deploy/release.
- No production code or test code changed. Runbook and README corrected; reports/progress added.

## Findings
- D-03: existing owner/private/cycle-chat callback checks are tested and fail closed;
  D-02 has no live entrypoint/factory; exact Telegram message-id is not bound; D-03
  broader authorization remains owner decision.
- D-04: current name+numeric-ID verification cannot distinguish same-name
  deletion/recreation; options A–D documented; no schema change.
- D-05: rename/transfer reject-by-default; numeric ID alone is not authorization.
- D-06: cross-repository/fork PR rejected by resolver; repository-is-fork/archived/private
  eligibility remains an owner policy gap.
- D-07: current `ReviewWorker` can claim any cycle, runs unbounded, and has no provider
  call/chunk budget; not ready for activation. Bounded one-shot design documented.
- D-08: reviewer key, review GitHub token, disposable resources, and Telegram target are
  absent/unauthorized. OpenHands key exists but is not authorized for live use.
- Provider: no entitlement/pricing/token/spend ceiling; theoretical upper bound up to
  80 calls/PR and 1,600 calls/20 PRs (times attempts). Live inference blocked.
- Config: `REVIEW_CI_TIMEOUT_MIN` parsed but unused; `REVIEW_MAX_INPUT_CHARS` and
  `REVIEW_REPOS` not wired into an R2–R7 worker factory. Runbook corrected.

## Verification
- Focused Phase B selection: 192 passed.
- Review-focused: 472 passed.
- Full Python: 4296 passed, 74 warnings, 319.12s.
- Node: 280 pass, 0 fail.
- pyflakes 0; compileall 0; Bandit High 0; pip-audit clean; `git diff --check` clean.
- Python 3.13.15 / pytest 9.0.3 / Node 24.22.2; Python 3.11 and remote CI not run.

## Remaining
- D-03 through D-09 owner decisions, bounded worker supervisor implementation, provider
  entitlement/spend limit, disposable GitHub/OpenHands/Telegram resources, independent
  review/R8. No live operation is authorized.

## Reports
- `docs/reviews/OHB2-R7-PHASE-B-READINESS-REPORT-20261125.md`
- `docs/reviews/OHB2-R7-AUTHORIZATION-AND-RESOURCE-MATRIX-20261125.md`
- `docs/reviews/OHB2-R7-TEMPORARY-WORKER-ACTIVATION-DESIGN-20261125.md`
- `docs/reviews/OHB2-R7-PROVIDER-COST-AND-DATA-EGRESS-REPORT-20261125.md`
- `docs/reviews/OHB2-R7-AUTHOR-SELF-REVIEW-20261125.md`
- Prior Phase A self-review archived as
  `docs/reviews/OHB2-R7-PHASE-A-AUTHOR-SELF-REVIEW-ARCHIVED-20261125.md`.

---

# PROGRESS — OHB2-R7-OWNER-DECISIONS-PACK (2026-11-25)

## Status
**`R7_OWNER_DECISIONS_PACK_READY_FOR_OWNER_REVIEW`.**
Plan-only/documentation-only. D-03 through D-08 remain `OWNER_DECISION_REQUIRED`; no
decision is approved. No live operation, worker activation, code/schema change, or Git
publication.

## Baseline
- Branch `agent/r6-review-delivery`; HEAD/main/origin/main
  `01079676351aac869d09d4d1747661cd6f07d82b`; tree
  `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc`; 569 tracked; 12 modified tracked;
  64 untracked. Working tree preserved; no destructive Git.

## Decisions prepared
- D-03: recommend current-owner revalidation at execution/delivery; current code lacks it
  and review delivery lacks the normal deletion-witness check.
- D-04: recommend canary-only owner attestation now; future numeric repository ID
  persistence as a separate schema decision. Existing records remain ineligible for
  continuity claims.
- D-05: recommend reject-rename-transfer; numeric ID is not authorization.
- D-06: recommend private-allowlisted-only; reject fork PRs, cross-repo PRs, fork/
  archived/deleted/recreated repositories, and visibility/ownership changes.
- D-07: recommend bounded one-shot supervisor design only; exact claim, one PR, one
  chunk/stage, four calls, one attempt, expiry, lease, explicit outbox delivery, audit;
  implementation remains separate.
- D-08: recommend keep-blocked until exact resources, least-privilege tokens, provider
  entitlement/spend cap, Telegram target, isolated DB, and cleanup are supplied.

## Gaps recorded
- D-07 standalone supervisor has no outbox worker; needs one explicit delivery step.
- One-PR canary must reject pending memberships to avoid multi-PR reservation.
- Expiry must be checked before every provider call/renewal.
- Four calls is valid only with one request/stage, one attempt, no retry/fallback.
- D-03 revocation gap and D-08 cost/egress gaps remain.

## Reports
- `docs/reviews/OHB2-R7-OWNER-DECISIONS-PACK-20261125.md`
- `docs/reviews/OHB2-R7-OWNER-DECISIONS-SELF-REVIEW-20261125.md`

## Verification
- Documentation-only checks: paths/references, recommendation-vs-approval, D-01/D-02
  preservation, no live-readiness claim, `git diff --check`, secret scan, targeted doc
  parity. No full test suite rerun; no executable change.
- No code/tests/schema/migrations changed; no OpenHands/GitHub/provider/Telegram call; no
  worker activation; no production DB; no commit/push/PR/merge/deploy/release.

---

# PROGRESS — OHB2-R7-OWNER-DECISIONS-PACK upgrade (2026-11-25)

## Status
**`R7_OWNER_DECISIONS_PACK_VERIFIED_WITH_NOTES`.** Documentation-only; D-03 through
D-08 remain `OWNER_DECISION_REQUIRED`; no decision is approved; no live readiness claim.

## What changed
- Upgraded `docs/reviews/OHB2-R7-OWNER-DECISIONS-PACK-20261125.md` to the required
  14-item format for each D-03..D-08, with decision summary + approval checklist first.
- Added D-03 lifecycle authorization table, D-04 explicit provenance cases, D-05
  per-event policy table, D-06 per-category eligibility table, D-07 14-issue analysis
  and test plan, and D-08 resource matrix/staged approval.
- Added provider cost/data-egress reconciliation and cross-decision consistency review.
- Replaced the self-review with the upgraded verification and findings.
- No production/test code, schema, migration, runtime wiring, worker, external call, or
  Git publication.

## Preserved decisions
D-01 B, D-02 Explicit-list, conversation-wide scope, one active cycle per conversation,
R1 exact-SHA, R3 read-only, R4 Blind/Adversarial + deterministic verdict, R5
lease/outbox, R6 report/owner acceptance. `REVIEW_ENABLED=1` remains config validation
only; R5 worker inactive; autopush disabled; independent review deferred; R8 not started.

## Final verification
- `git diff --check`: clean, exit 0.
- `pytest -q tests/test_doc_code_parity.py`: 16 passed.
- Report path/reference check: no missing references.
- Secret-pattern scan: no matches.
- Full test suite not rerun; no executable change.
- Git: branch/HEAD/main/origin/main/tree unchanged; no commit/push/PR/merge/deploy/release.

---

# PROGRESS — OHB2-R7-OWNER-APPROVAL-RECORD-AND-IMPLEMENTATION-READINESS (2026-11-26)

## Status
**`R7_OWNER_APPROVALS_RECORDED_WITH_NOTES`.** Documentation-only. D-03–D-06 are
`APPROVED` policies; D-04b is `DEFERRED`; D-07 is `APPROVED_DESIGN_ONLY`; D-08 is
`APPROVED_BLOCKED`. No implementation or live operation is authorized.

## Recorded approvals
- D-03: `current-owner-revalidation`.
- D-04: `canary-only-owner-attestation`.
- D-04b: `persist-numeric-repository-id` — `DEFERRED`, no schema work.
- D-05: `reject-rename-transfer`.
- D-06: `private-allowlisted-only`.
- D-07: `approve-bounded-canary-supervisor-design` — design only.
- D-08: `keep-blocked`.

## Artifacts
- Updated `docs/reviews/OHB2-R7-OWNER-DECISIONS-PACK-20261125.md` §11 with the
  authoritative owner approval record and extended status vocabulary.
- Created `docs/reviews/OHB2-R7-APPROVED-DECISIONS-IMPLEMENTATION-PLAN-20261126.md`
  with WP-01..WP-06 and the dependency/authorization matrix.
- Added a post-approval addendum to
  `docs/reviews/OHB2-R7-OWNER-DECISIONS-SELF-REVIEW-20261125.md`.

## Preserved
D-01 B, D-02 Explicit-list, conversation-wide scope, one active cycle, Blind/Adversarial
separation, deterministic verdict, R1–R6, independent-review deferral, autopush disabled,
`REVIEW_ENABLED=1` config-only, R5 worker inactive, R8 not started.

## Verification
- `git diff --check`: clean, exit 0.
- `pytest -q tests/test_doc_code_parity.py`: 16 passed.
- Approval statuses, D-04b deferred, D-07 design-only, D-08 blocked, references, and
  secret scan checked.
- No code/tests/schema/runtime/worker/credential/resource/external call/Git publication.

---

# PROGRESS — OHB2-R7-WP01-D03-AUTHORIZATION-REVALIDATION (2026-11-26)

## Status
**`WP01_LOCAL_IMPLEMENTATION_AND_VERIFICATION_COMPLETE`.** Local implementation and
negative tests only. No WP-02..WP-06 work, no D-04b schema work, no live/provider/
GitHub/Telegram call, no worker activation, no production DB, no deployment, no commit/
push/PR/merge/release.

## Acceptance criteria
1. One read-only authorization helper returns allow/deny with safe reason codes.
2. Current `Config.owner_id` is bound to execution, report generation, and delivery.
3. Owner/deletion/watched checks run before each provider stage, before report
   generation, before delivery claim/send, and before marking sent.
4. Revocation/owner change/deletion/wrong chat/group/channel/DB-read failure fail closed.
5. Lease/epoch fencing and R6 owner acceptance remain unchanged.
6. Negative tests cover the required D-03 cases.

## Implemented
- `bot/review/authorization.py`: new `revalidate_review_authorization()` and
  `ReviewAuthorizationError`; no provider/Telegram/DB mutation.
- `bot/review/worker.py`: `ReviewRunner(owner_id=...)` and `_authorize()` calls at
  execution start, before each membership collection, before Blind, before
  Adversarial, before each provider request, and before cycle completion.
- `bot/review/report.py`: `ReviewReportService(owner_id=...)` revalidates before
  generating/scheduling a report.
- `bot/outbox.py`: delivery revalidates before report claim, immediately before CAS,
  immediately after CAS/before send, and after send before marking sent; retryable DB
  read failures return the row to `pending`, explicit denial fails closed.
- `bot/app.py`: passes `config.owner_id` to the report service and outbox worker.
- Tests: `tests/test_review_authorization_revalidation.py` (39 focused tests), plus
  owner/watched setup updates in existing review tests.

## Verification
- `pytest -q`: **4335 passed, 0 failed** (full suite, 328.54s).
- Focused WP-01 tests: **39 passed**.
- `node --test tests/frontend/*.test.js`: **280 pass, 0 fail**.
- `pyflakes bot/ automation/ tools/ main.py tests/`: clean.
- `compileall`: clean.
- `bandit -r ... -lll -s B613`: **0 High** (7 Low, 20 Medium pre-existing).
- `pip-audit -r requirements-dev.txt`: **no known vulnerabilities**.
- `git diff --check`: clean.

## Not implemented / not verified
- No live Telegram send, no real provider call, no GitHub network call.
- WP-02..WP-06 and D-04b remain out of scope.
- No worker activation or production deployment.

---

# PROGRESS — OHB2-R7-WP02-D04-TEMPORARY-OWNER-ATTESTATION (2026-11-26)

## Status
**`WP02_D04_BLOCKED`.** The safe, durable, immutable attestation lifecycle cannot be
implemented within the existing schema without a forbidden schema change. No
implementation code, tests, schema, migration, worker, external call, or Git
publication was performed.

## Blocker
No existing table can durably and atomically store the attestation ID, owner,
conversation, exact creation-job linkage, repository identity commitment/full name,
explicit PR selection, lifecycle transitions, expiry, fingerprint, and consumption
binding. `settings` is mutable and not append-only; `auto_review_owner_acceptance` is
R6 report acceptance and must not be reused for repository linkage; other immutable
tables are domain-specific.

A minimal separately reviewable design is documented in
`docs/reviews/OHB2-R7-WP02-D04-TEMPORARY-OWNER-ATTESTATION-IMPLEMENTATION-REPORT-20261126.md`.
D-04b numeric-ID persistence remains deferred and untouched.

## Verification
- Relevant existing tests: **235 passed, 0 failed**.
- Full Python suite: **4335 passed, 0 failed** (323.24s).
- Node: **280 pass, 0 fail**.
- `pyflakes` exit 0; `compileall` exit 0; `git diff --check` exit 0.
- `bandit`: **0 High** (7 Low, 20 Medium pre-existing); `pip-audit`: no known
  vulnerabilities; doc parity: **16 passed**.
- No D-04 tests added because no safe D-04 implementation exists; required D-04 cases
  remain blocked.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8 not started. D-04b deferred; WP-03..WP-06 not implemented.

---

# PROGRESS — OHB2-R7-WP03-D05-REJECT-RENAME-TRANSFER (2026-11-26)

## Status
**`WP03_D05_PASS_WITH_NOTES`.** D-05 is implemented for the authorized D-01 B/D-02
linkage and review boundaries. D-04/WP-02 remains blocked and incomplete; D-04b is
deferred and untouched.

## Implemented
- `GitHubClient` rejects every 3xx with `GitHubRedirectError`; redirects are never
  followed (`follow_redirects=False`).
- `get_repository` rejects a canonical full name different from the requested name.
- `ConversationMembershipResolver` re-reads repository identity after all PR/branch
  reads; rename, transfer, ID change, redirect, malformed response, and API failure
  fail closed with explicit reason codes.
- Existing D-01 B, D-02 explicit-list, WP-01 authorization, R5 lifecycle, and R6
  acceptance/report/delivery behavior are unchanged.

## Verification
- New D-05 tests: **23 passed, 0 failed**.
- Related D-05/resolver/canary/GitHub/authorization/lifecycle/report/delivery tests:
  **302 passed, 0 failed**.
- Full Python suite: **4358 passed, 0 failed** (318.70s).
- Static/security/doc checks recorded in the WP-03 report.

## Remaining limitations
Same-name deletion/recreation cannot be distinguished without D-04b; the full name is
not permanent identity. A residual TOCTOU window remains between the final identity
re-read and reservation/execution. D-04/WP-02 remains blocked.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8 not started. D-04b deferred; WP-04..WP-06 not implemented; no live Canary.

---

# PROGRESS — OHB2-R7-WP04-D06-PRIVATE-ALLOWLISTED-ONLY (2026-11-26)

## Status
**`WP04_D06_BLOCKED`.** Private/allowlisted/fork/archive/deletion/redirect/PR and
revalidation controls are implemented and tested. The required same-name
deletion/recreation rejection remains unprovable without D-04b, so WP-04 is not
claimed complete.

## Implemented
- `bot/review/eligibility.py`: exact `private is True`, `fork is False`,
  `archived is False`, and malformed-identity rejection.
- `bot/review/resolver.py`: D-06 checks after D-01 B/D-02/D-05 identity checks and
  after every PR/branch read.
- `bot/review/collector.py`: D-06 revalidation before evidence and after all evidence
  reads.
- `bot/config.py` rejects duplicate normalized `REVIEW_REPOS` entries; the GitHub
  client rejects duplicate normalized allowlist inputs.
- Existing exact allowlist (`GitHubClient._repo`), D-05 redirects, WP-01 authorization,
  exact-SHA checks, immutable memberships, R5 leases/fencing, and R6 report/delivery
  remain unchanged.

## Verification
- New D-06 tests: **23 passed, 0 failed**.
- Related D-06/GitHub/resolver/linkage/collector/authorization/lifecycle/report/
  delivery tests: **400 passed, 0 failed**.
- Full Python suite: **4383 passed, 0 failed** (329.37s).
- Config tests: **42 passed**; node: **280 pass**; static/security/doc checks
  recorded in the WP-04 report.

## Blocker
Same-name deletion/recreation before current resolution cannot be distinguished with
the approved data model. D-04b is deferred and numeric-ID persistence is forbidden.
No digest, fingerprint, identity token, or name heuristic was invented.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started. D-04b deferred; WP-02 blocked; WP-05/WP-06 not started; no live
Canary.

---

# PROGRESS — OHB2-R7-WP02-D04-ATTESTATION-STORAGE-BLOCKER-RESOLUTION (2026-11-26)

## Status
**`WP02_D04_OWNER_DECISION_REQUIRED`.** Investigation and design complete; no
implementation, schema, migration, runtime, worker, or test change.

## Findings
- `settings` is mutable (`ON CONFLICT DO UPDATE`), has no immutability triggers, and
  cannot be a durable attestation ledger.
- `auto_review_owner_acceptance` is immutable but R6 report-bound
  (`review_id`/`report_version`, `OWNER_ACCEPTANCE`, `ACCEPT|REJECT`); reuse is
  forbidden and semantically wrong.
- `auto_review_provider_snapshots`, `auto_review_memberships`,
  `auto_review_evidence`, and `auto_review_reports` are immutable but domain-bound;
  none can represent pre-cycle owner consent with expiry/consumption.
- `auto_reviews` and `auto_review_pending_memberships` are mutable review state;
  `creation_jobs` is the correct D-01 B context source but not an attestation store.
- No existing non-database mechanism provides durable atomic append-only attestation.

## Recommended design
Dedicated additive immutable `canary_owner_attestations` header plus append-only
`canary_owner_attestation_events`; exact owner/conversation/chat/creation-job/repository
full name/PR-set binding; expiry, rejection, revocation, one-time consumption,
transactional `BEGIN IMMEDIATE` confirmation/consumption, no R6 reuse, no numeric-ID
persistence. This requires separate schema authorization.

## D-04b / WP-04 conflict
D-04 can be implemented name-bound with an explicit same-name recreation limitation,
but D-06 cannot reject same-name recreated repositories without D-04b. The design does
not invent a digest/identity substitute and does not claim permanence. WP-04 remains
`WP04_D06_BLOCKED`.

## Verification
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this report and this additive PROGRESS entry were created by this task.
- No schema/migration/runtime/config/test changes; no full suite claimed as D-04 proof.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started, D-04b deferred, WP-02 blocked, WP-05/WP-06 not started, no live
Canary.

---

# PROGRESS — OHB2-R7-WP02-D04-FINAL-OWNER-DECISION-PACK (2026-11-26)

## Status
**`WP02_D04_DECISION_PACK_READY_WITH_NOTES`.** Owner decision pack prepared; no
implementation, schema, migration, runtime, worker, configuration, or test change.

## Decisions prepared
- `OD-R7-D04-SCHEMA-01`: approve dedicated `canary_owner_attestations` +
  `canary_owner_attestation_events`, or reject and request an alternative.
- `OD-R7-D04-SCOPE-02`: B1 name-bound without numeric ID and with same-name limitation,
  or B2 request a separate D-04b decision.
- `OD-R7-D04-AUTH-03`: A1 pre-cycle WP-01-equivalent helper, or A2 existing-cycle
  authorization.
- `OD-R7-D04-LIFECYCLE-04`: lifecycle package with one-time consumption, append-only
  events, revocation, fixed TTL; exact TTL remains a separate pending parameter.
- `OD-R7-D04-INTEGRATION-05`: I1 exact `creation_job_id` binding and atomic consumption
  with reservation, or I2 reject/revise.

## Approval state
All five decisions are **PENDING / NOT APPROVED**. No owner selection was found in
`docs/decisions/`, `docs/reviews/`, or `.agent/PROGRESS.md`. Inclusion in the pack and
prior recommendations are not approvals.

## Constraints preserved
D-04b remains deferred and untouched; no numeric-ID persistence/backfill; B1 keeps
WP-04 `WP04_D06_BLOCKED`. WP-02 remains blocked; WP-05/WP-06 not started; D-07
design-only; D-08 blocked; no live Canary or worker.

## Verification
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this decision pack and this additive PROGRESS entry were created by this task.
- No full suite claimed as D-04 verification.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started, D-04b deferred, WP-02 blocked, WP-05/WP-06 not started, no live
Canary.

---

# PROGRESS — OHB2-R7-WP02-D04-B1-OWNER-APPROVAL-AND-REMAINING-DECISIONS (2026-11-26)

## Status
**`WP02_D04_B1_RECORDED_AND_REMAINING_DECISIONS_READY`.** B1 recorded; four decisions
remain pending; no D-04 implementation, schema, migration, runtime, config, or test
change.

## B1 approval
- Decision: `OD-R7-D04-SCOPE-02`
- Selected option: **B1**, status **APPROVED**
- Date/source: 2026-11-26, explicit owner statement «موافق» in ChatGPT conversation
- Scope: name-bound attestation without numeric repository ID; D-04b remains deferred;
  same-name deletion/recreation limitation accepted; WP-04 remains blocked.
- B1 does not authorize schema, authorization timing, lifecycle/TTL, integration,
  implementation, migration, or numeric-ID work.

## Remaining decisions (PENDING / NOT APPROVED)
- `OD-R7-D04-SCHEMA-01`: APPROVE/REJECT dedicated `canary_owner_attestations` +
  `canary_owner_attestation_events`.
- `OD-R7-D04-AUTH-03`: A1 pre-cycle WP-01-equivalent helper or A2 existing-cycle
  authorization.
- `OD-R7-D04-LIFECYCLE-04`: lifecycle package with one-time consumption, append-only
  events, revocation; exact TTL remains unselected and requires explicit owner choice.
- `OD-R7-D04-INTEGRATION-05`: I1 exact `creation_job_id` binding and atomic consumption
  with reservation, or I2 reject/revise.

## Constraints
D-04b remains deferred and untouched; no numeric-ID persistence/backfill. WP-04 remains
`WP04_D06_BLOCKED`; WP-02 remains blocked; WP-05/WP-06 not started; D-07 design-only;
D-08 blocked; no worker, Canary, or external operation.

## Verification
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this additive report and this PROGRESS entry were introduced by this task.
- No full suite claimed as D-04 implementation verification.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started, D-04b deferred, WP-02 blocked, WP-05/WP-06 not started, no live
Canary.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-TECHNICAL-VALIDATION (2026-11-26)

## Status
**`WP02_D04_SCHEMA_DESIGN_NEEDS_REVISION`.** Read-only validation complete; owner schema
approval remains pending; no implementation, schema, migration, runtime, config, or test
change.

## Findings
- Actual SQLite uses WAL, `busy_timeout=5000`, fail-closed `foreign_keys=ON`, and
  `BEGIN IMMEDIATE` reservation transactions.
- Existing immutable tables use only `BEFORE UPDATE`/`BEFORE DELETE` `RAISE(ABORT)`
  triggers; no transition triggers or generic state table exists.
- Proposed two-table schema lacks SQLite-level one-active-attestation uniqueness,
  transition enforcement, `from_state`/`to_state`, `reason_code`, actor type, and
  required consumption operation keys/review uniqueness.
- A2 is not fully representable because the immutable header has no review-cycle
  reference; A1 is compatible. I1 is compatible; I2 rejects integration.
- B1 remains intact: no numeric repository ID or identity substitute; D-04b deferred;
  same-name limitation unavoidable; WP-04 remains blocked.

## Verification
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this report and this additive PROGRESS entry were introduced.
- Existing tests were inspected, not run as proof of unimplemented D-04 behavior.

## Preserved
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started, D-04b deferred, WP-02 blocked, WP-05/WP-06 not started, no live
Canary. `OD-R7-D04-SCHEMA-01` remains pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-DESIGN-REVISION-V2 (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V2_READY_FOR_OWNER_REVIEW`.** Design revision complete; owner schema
approval pending; no implementation, schema, migration, trigger, index, config, or test
change.

## Revision
- Added stable semantic `binding_key` excluding generation.
- Added `canary_owner_attestation_state` with partial unique active-binding index.
- Added `from_state`/`to_state`, actor type/id, reason code, binding reference.
- Added transition guards/projection triggers as unexecuted design.
- Added required review/operation key, unique consumed review, atomic I1 reservation
  design.
- Added optional `authorization_mode`/`bound_review_id` to keep A1/A2 open.
- Added creation-job revalidation at request, confirmation, and consumption.

## Preserved
B1 approved only for name-bound/no-numeric-ID scope; D-04b deferred; WP-04
`WP04_D06_BLOCKED`; D-04 implementation not started; WP-02 blocked; WP-05/WP-06 not
started; D-07 design-only; D-08 blocked; no worker/Canary; `OD-R7-D04-SCHEMA-01`,
AUTH-03, LIFECYCLE-04, INTEGRATION-05 remain pending.

## Verification
- DDL reviewed logically only; **not executed**.
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this report and this additive PROGRESS entry were introduced.
- No tests added or modified; no runtime claim.

## Preserved baseline
D-01 B, D-02 explicit-list, conversation-wide scope, one active cycle, R1–R6, WP-01
authorization, R5 worker inactive, autopush disabled, independent review deferred,
R8/R9 not started, D-04b deferred, WP-02 blocked, WP-05/WP-06 not started, no live
Canary.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-V2-ISOLATED-SQLITE-VALIDATION (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V2_NEEDS_REVISION`.** Isolated SQLite experiment complete; no
application DB/schema/code/config/test change.

## Experiment
- SQLite **3.46.1**, disposable `/tmp/ohb2-d04-v2-*` file databases.
- Exact v2 table/index/append-only trigger DDL from the v2 report executed.
- WAL, `busy_timeout=5000`, `foreign_keys=ON`, `BEGIN IMMEDIATE`.
- Transition/projection trigger SQL was **not present** in v2; those tests are
  NOT_TESTED, not invented.

## Findings
- Tables, indexes, exact append-only triggers create; FK checks pass.
- Partial active-binding index works when a state row exists; a header without state
  can still be inserted (B6).
- Exact v2 accepts invalid transitions, consumption without acceptance, revocation after
  consumption, A2 bound-review mismatch, expiry after expiration, and arbitrary reason
  codes.
- Exact v2 accepts a second confirmation state update and concurrent expiry+acceptance
  events; no state/event projection trigger.
- Consumption CHECKs and unique review/operation indexes work; FK RESTRICT and
  append-only triggers work; transaction rollback works.

## Verification
- No application DB opened.
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this report and this additive PROGRESS entry were introduced.
- No tests added/modified; no runtime claim for unimplemented D-04.

## Preserved
B1 name-bound approval only; D-04b deferred; WP-02 blocked; WP-04 `WP04_D06_BLOCKED`;
WP-05/WP-06 not started; D-07 design-only; D-08 blocked; no worker/Canary; schema
approval, AUTH, LIFECYCLE/TTL, and INTEGRATION remain pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-DESIGN-REVISION-V3 (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V3_DESIGN_READY_FOR_OWNER_REVIEW`.** Design-only; complete SQL
proposal; no DDL executed.

## Revision
- Header `AFTER INSERT` bootstrap creates `REQUESTED` event then pending state.
- State insert guard requires the initial request event; active partial unique index
  prevents header-only orphan and generation bypass.
- Table CHECKs + event transition guard enforce the exact lifecycle; state update guard
  requires the latest matching event.
- Event header/actor/reason guard enforces binding equality, owner ID, actor pairing, and
  a finite reason-code lookup.
- Time guard uses explicit caller timestamps and `julianday` for expiry.
- A2 guard enforces exact `bound_review_id`; A1 binds review at consumption.
- Append-only, FK RESTRICT, and no-cascade audit behavior retained.
- Idempotency constraints: unique active state, event type, consumed review, and
  `(attestation_id,operation_key)`.

## Verification
- DDL/triggers reviewed statically only; **not executed**.
- No application DB, schema, migration, code, config, or test change.
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this report and additive progress introduced.

## Preserved
B1 name-bound approval only; D-04b deferred; WP-02 blocked; WP-04
`WP04_D06_BLOCKED`; WP-05/WP-06 not started; D-07 design-only; D-08 blocked; no
worker/Canary; SCHEMA approval, AUTH, LIFECYCLE/TTL, and INTEGRATION remain pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-V3-ISOLATED-SQLITE-VALIDATION (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V3_SQLITE_VALIDATED_WITH_NOTES`.** Isolated only; no application
DB/schema/code/config/test change.

## Experiment
- SQLite **3.46.1**, disposable `/tmp/ohb2-d04-v3-*` file databases.
- Extracted 13 exact v3 SQL blocks (409 lines), SHA-256
  `26e90800f29616cdd384ae4a09437a0e7da3c31cbca2e0d9b88ce551e9148902`; installed
  exactly, with only parent fixture tables added.
- 15 triggers, 4 tables, 3 reason seeds, FK check empty.

## Results
- PASS: header bootstrap (one REQUESTED + pending state); no header-only orphan; active
  binding uniqueness; generation after terminal; all permitted transitions; invalid
  transitions; event binding/actor/reason; A2 exact review; A1 review binding; expiry;
  revocation; idempotency uniqueness; FKs; append-only; true concurrency races; rollback.
- NOT_TESTED: atomic review reservation/membership (no app integration); failed
  projection update (no safe fault path); repeat installation (not claimed idempotent).
- No critical v3 SQL failure observed; no v4 required by this validation.

## Verification
- Only disposable DBs used; no application DB opened.
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only validation report + additive PROGRESS introduced.

## Preserved
B1 name-bound approval only; D-04b deferred; WP-02 blocked; WP-04
`WP04_D06_BLOCKED`; WP-05/WP-06 not started; D-07 design-only; D-08 blocked; no
worker/Canary; SCHEMA approval, AUTH, LIFECYCLE/TTL, and INTEGRATION remain pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-V3-INDEPENDENT-REVIEW (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V3_INDEPENDENT_REVIEW_NEEDS_REVISION`.** Review-only; no source,
app DB, schema, migration, config, test, or runtime change.

## Independent evidence
- Exact v3 extraction: 13 blocks, 397 content / 409 joined lines, SQL hash
  `26e90800f29616cdd384ae4a09437a0e7da3c31cbca2e0d9b88ce551e9148902`.
- Fresh exact schema: 4 tables, 15 triggers, 5 named indexes, 3 seeds, FK empty.
- **CRITICAL F01:** `INSERT OR IGNORE` header gen2 → header+REQUESTED, state NULL.
- **CRITICAL F02:** `INSERT OR REPLACE` header gen2 → base state deleted, target
  pending without terminal event.
- **HIGH F03:** `CONSUMED` at 12:05 accepted after `ACCEPTED` at 12:10.
- **HIGH F04:** v3 lacks v2 §8.1 canonical binding spec; identical B1 fields with
  different keys produced 2 active states.
- **HIGH F05:** A1/A2 accepted `auto_reviews` from another conversation/chat.
- **HIGH F06:** v3 validation omitted conflict clauses/chronology/canonicalization.
- Also recorded PR/digest shape-only, mutable parent linkage, system-invalidation gap,
  one-time install, and idempotency ambiguity.
- `NOT_TESTED`: I1 atomic reservation; failed projection update; full validation
  concurrency matrix (partly `REPORT_ONLY`).

## Verification
- Independent concurrency: two requests → one OK/one state unique; two confirmations
  → one OK/one transition error.
- Documentation/code parity: 16 passed.
- `git diff --check`: clean.
- Only this review report and additive PROGRESS introduced.

## Preserved
B1 name-bound approval only; D-04b deferred; WP-02 blocked; WP-04
`WP04_D06_BLOCKED`; WP-05/WP-06 not started; D-07 design-only; D-08 blocked; no
worker/Canary; SCHEMA approval, AUTH, LIFECYCLE/TTL, and INTEGRATION remain pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-V4-DESIGN-AND-ISOLATED-VALIDATION (2026-11-26)

## Status
**`WP02_D04_SCHEMA_V4_READY_FOR_OWNER_REVIEW`.** DESIGN_ONLY + SQL_VALIDATED;
application not implemented/integrated. No source, app DB, schema, migration, config,
test, runtime, provider, worker, or Canary change.

## Deliverables
- `docs/reviews/OHB2-R7-WP02-D04-SCHEMA-DESIGN-REVISION-V4-20261126.md`.
- This additive PROGRESS section only.

## v4 SQL validation
- Exact SQL SHA-256 `d1731c077c72d022820a5fcfa331525cab3db399e8946a4074f9d3b70c8e75a4`.
- 365 SQL lines; 7 canary tables; 27 triggers; 6 named indexes; 3 reason seeds.
- Fresh DB: SQLite 3.46.1, FK ON (read-back 1), WAL, busy_timeout 5000,
  `BEGIN IMMEDIATE`; FK check `[]`.
- Exact SQL extracted from the report installs successfully.

## F01–F06
- F01/F02: header insert guard, semantic registry, state guard, and bootstrap checks
  block `INSERT OR IGNORE`/`REPLACE`, `ON CONFLICT`, `UPDATE OR REPLACE` active-header
  and state-deletion paths. Observed target `(0,0,0)`; base remains pending.
- F03: fixed UTC microsecond format; nondecreasing chronology; earlier consumed
  rejected; equal timestamp accepted; invalid rejected.
- F04: canonical 13-field JSON/SHA helper, fixed vectors, semantic binding registry;
  same fields/different key rejected; distinct semantic binding accepted.
- F05: review-link trigger validates parent conversation/chat/repository/status/scope
  and exact PR membership; A1/A2 modes supported without AUTH selection. Creation-job
  and owner-current checks remain application-only.
- F06: conflict, chronology, canonical, parent, I1, concurrency, install matrix in
  the v4 report.

## I1 and races
- Fixture I1 exact: review=1, memberships=2, consumed=1, link=1.
- Wrong-parent I1: review/membership/consumed=0; state unchanged; no link.
- No-parent consumption: state remains accepted.
- Concurrent requests/confirmations/consumption: one success, one guarded error;
  expiry race ends expired; busy lock observed.
- Actual application reservation/API integration remains
  `APPLICATION_INTEGRATION_NOT_TESTED`.

## Residual / limits
- Install/repeat/partial recovery is one-shot: repeat fails `table ... already exists`;
  partial prefix leaves 2 tables and full recovery fails. Future installer must use
  `IF NOT EXISTS`/schema version or a transactional install.
- One-PR/pending-membership merge, creation-job/owner/GitHub checks, and provider
  authorization remain application/external and are not tested.
- No separate system-invalidation event; LIFECYCLE/TTL pending.
- D-04b remains deferred; B1 same-name limitation remains; WP-04 blocked.
- No independent third-party review; author self-review only.
- No owner approval, implementation authorization, commit, push, PR, merge, deploy,
  fetch, pull, external API, worker, or Canary.

## Preserved
B1 name-bound approval only; D-04b deferred; WP-02 blocked; WP-04
`WP04_D06_BLOCKED`; WP-05/WP-06 not started; D-07 design-only; D-08 blocked; no
worker/Canary; SCHEMA approval, AUTH, LIFECYCLE/TTL, and INTEGRATION remain pending.

---

# PROGRESS — OHB2-R7-WP02-D04-SCHEMA-V4-OWNER-DECISION-PACK (2026-11-26)

## Task and result
- **Task ID:** `OHB2-R7-WP02-D04-SCHEMA-V4-OWNER-DECISION-PACK`.
- **Result:** `READY_FOR_OWNER_DECISION`.
- **Report:** `docs/reviews/OHB2-R7-WP02-D04-SCHEMA-V4-OWNER-DECISION-PACK-20261126.md`.
- **Advisory recommendation:** **CONDITIONAL APPROVAL** of v4 design; owner decision not
  made or recorded.

## Evidence
- Exact v4 SQL SHA-256 `d1731c077c72d022820a5fcfa331525cab3db399e8946a4074f9d3b70c8e75a4`,
  365 lines; clean isolated install: 7 tables, 27 triggers, FK `[]`.
- Independently re-executed from exact report SQL: clean install, normal boot,
  F01/F02 active conflict, F03 earlier/tie, F04 binding twin, F05 wrong chat, I1 exact,
  repeat/partial install failure.
- Remaining v4 matrix entries are `REPORTED_ONLY`/`SOURCE_CONFIRMED`; application
  integration is `APPLICATION_NOT_TESTED`; no third-party independent review.

## Critical findings for decision
- F01/F02/F03 schema bypasses are closed within the tested boundary.
- F04/F05 are schema support plus mandatory application controls (canonical helper,
  current owner, creation job, GitHub/D-05/D-06, PR source, one-PR/pending merge).
- Repeat installation fails; partial installation leaves 2 objects and full rerun
  fails. This is a HIGH implementation/migration prerequisite, not proof of a logical
  schema bypass; `IF NOT EXISTS` alone is insufficient.
- Actual reservation/I1 integration is fixture-only; no application implementation.
- No CRITICAL/HIGH schema-logical bypass remains within the tested v4 boundary, but
  HIGH implementation/migration/application risks remain (R-01–R-03 in report).

## Outstanding owner decisions
- `OD-R7-D04-SCHEMA-01`: `PENDING — NOT APPROVED`.
- `OD-R7-D04-AUTH-03`: `PENDING`.
- `OD-R7-D04-LIFECYCLE-04`: `PENDING`.
- `OD-R7-D04-INTEGRATION-05`: `PENDING`.
- D-04b `DEFERRED`; B1 name-bound; WP-02 blocked; WP-04 `WP04_D06_BLOCKED`;
  WP-05/WP-06 not started; D-07 design-only; D-08 blocked.

## Verification / scope
- `tests/test_doc_code_parity.py`: 16 passed.
- `git diff --check`: clean.
- No application code/schema/migration/config/test/DB change.
- No GitHub/OpenHands/Telegram/provider call; no worker/Canary.
- No commit, push, PR, merge, deploy, fetch, pull.
- Autopush disabled/inactive.

## OHB2-REMOVE-CHAT-FORWARDING-AND-CANCEL (2026-11-27)

- **Goal:** remove chat-forwarding UX, forwarding-specific automatic route state,
  `/cancel`, the `إلغاء التوجيه` button, callbacks, and obsolete pause state.
- **Preserve:** manual copy (`عرض للنسخ اليدوي`), ordinary prompt submission, explicit
  reply/newchat/reposearch, persistent last-accessed `/chat` behavior, Mini App,
  deletion/archive/inbox/status, F-01 cleanup, F-02 queued-ack wording, F-07 CAS.
- **Acceptance criteria:**
  1. Opening a conversation emits no forwarding instruction and creates no `route`
     forwarding state; `last_accessed` remains the ordinary selection.
  2. `/cancel`, `cancelroute`, and `إلغاء التوجيه` are absent from commands,
     callbacks, keyboards, and help; legacy route/pause rows cannot redirect or block
     ordinary text.
  3. Manual-copy and ordinary prompt submission/selection still work; unavailable
     targets produce an explicit error with no fallback/creation.
  4. F-01/F-02/F-06/F-07 behavior is verified in the resulting code; no new
     architecture/schema/worker is introduced.
  5. Focused, full Python, frontend, static, doc-parity, security, and diff checks pass
     or any failure is reported honestly.
- **Baseline:** branch `main`, HEAD `9a34a3a0006b1367f0ff089a083f1eaf1b1251c0`,
  tree `0409516d81ec5d360b8c3d19c80730b1f78865f2`, clean tree; focused baseline 335
  passed; previous identical-tree full suite 4413 passed.
- **Implementation:**
  - Removed `/cancel` from `BOT_COMMANDS`, help text, and `build_application`; removed
    `cancel_route`/`cancel_route_button`, the `cancelroute` callback/pattern, and the
    `إلغاء التوجيه` keyboard button.
  - Opening a conversation now clears transient awaiting state and persists only
    `last_accessed_conversation_id` atomically with the update outcome; no `route` row,
    title, or forwarding instruction is created.
  - Ordinary text uses only `last_accessed`; legacy `route` rows and `routing_paused:*`
    settings are inert (no redirect, no blocking, no automatic renewal).
  - Removed `pause_routing`/`resume_routing`/`is_routing_paused` and the pause flag from
    atomic state helpers; document upload and accompanying attachment text use the
    persisted last-accessed target instead of `route`.
  - Updated affected regression tests and added
    `tests/test_remove_chat_forwarding_and_cancel.py` for removal boundaries.
- **Verification (final):**
  - Focused forwarding/attachment/handler suite: 279 passed; document/attachment suite:
    146 passed.
  - Full Python: **4407 passed, 0 failed** (74 pre-existing warnings; 327.06s).
  - Node frontend: **280 pass / 0 fail**.
  - `pyflakes`: 0; Bandit High: 0 (7 Low/22 Medium); pip-audit: no known vulnerabilities;
    `git diff --check`: clean.
  - Residual symbol grep: no `/cancel`, `cancelroute`, `cancel_route`,
    `cancel_route_button`, `إلغاء التوجيه`, `routing_paused`, `pause_routing`,
    `resume_routing`, or `is_routing_paused` in production/docs; only generic
    `cancelled` status strings remain.
- **Not verified:** Python 3.11/GitHub Actions CI was not run locally (local Python
  3.13.15); no live Telegram/OpenHands call. No commit/push/PR/deploy performed.
- **Status:** `OHB2_REMOVE_CHAT_FORWARDING_AND_CANCEL_COMPLETE` — local verification
  green; independent review not performed.

---

# PROGRESS — OHB2-AUTOMATIC-CONVERSATION-REFRESH-REMEDIATION (2026-11-24)

## Task and provenance
- **Task ID:** `OHB2-AUTOMATIC-CONVERSATION-REFRESH-REMEDIATION`.
- **Branch:** `agent/automatic-conversation-refresh`.
- **Reviewed commit:** `5e893c68eef8935c45f8510cbc65857b966edfc5`; parent
  `857b8c3aa4ec98edba880bd4a39b8cb2f79e9717` (`feat: auto-refresh active conversation views`).
- **Goal:** remediate the prior independent review's HIGH display/scheduling failures
  (F1/F2) and the medium ambiguity/cache/multi-message/load/lifecycle risks without
  changing unrelated behavior.

## Acceptance criteria
1. A refresh target is unique per rendered Telegram message; only one active target per
   `(chat_id, message_id)`; another conversation on the same message supersedes the old
   target. Same conversation on two messages remains two independent targets.
2. Every navigation/action that reuses the message supersedes the target before editing;
   an in-flight or stale worker cannot edit, finish, defer, reactivate, or cache after
   losing ownership.
3. Leases use a unique token plus target token/generation; finish/defer/deactivate are
   CAS against the exact claimed ownership. Prompt-success immediacy cannot be overwritten
   by an older terminal completion.
4. Empty metadata is retryable, not deletion proof; confirmed 404/tombstone/unauthorized
   stop polling; 5xx/429/empty retry with bounded backoff; invalid identifiers stop safely.
5. Exchange cache stays current for copy/full, never poisons on failure/supersede, and is
   bounded/isolated per conversation.
6. Long-message fallback tracks the actual replacement message (not the old callback
   message); deletion/retention cleanup is bounded; old `(telegram_id, conversation_id)`
   schema migrates non-destructively.
7. Full Python/frontend/static/doc-parity/security checks pass; no commit/push/PR unless
   separately directed.

## Implementation
- `bot/db.py`: per-message `view_id`/`target_token`/`superseded`/`generation`/lease
  columns; partial unique active-message index; non-destructive legacy migration; CAS
  finish/defer/deactivate; message invalidation; deletion-row cleanup; bounded inactive
  retention; current-target/count helpers.
- `bot/refresh.py`: re-read target, reject inactive/superseded/stale lease, re-check before
  edit and before finish; CAS worker writes; `superseded` terminal/retryable classification;
  exchange cache; explicit `REFRESH_MAX_CONCURRENT=1`.
- `bot/handlers.py`: `_invalidate_refresh_target` before navigation edits; actual message
  returned from long fallback; same-message identity preserved.
- `bot/files.py`: `AMBIGUOUS` status + opt-in `empty_is_ambiguous` for refresh.
- `bot/app.py`: shared exchange cache; startup retention prune.
- `bot/sender.py`: return last actual long message.
- `docs/OPERATIONS_RUNBOOK.md`: target identity/lease/retention semantics.
- `tests/test_automatic_conversation_refresh_remediation.py`: 21 focused test functions
  (24 cases including parametrization).

## Verification
- Full Python: **4385 passed, 0 failed** (77 warnings; 323.00s); focused refresh/
  navigation/schema/app suite after final polish: **170 passed**.
- Node frontend: **272 pass / 0 fail**; npm lint and build pass.
- `pyflakes`: 0; Bandit High: 0; pip-audit: no known vulnerabilities; `git diff --check`
  clean.
- Migration verified against a real old schema (one row and duplicate-message cases).
- In-flight barrier test: supersede while `get_last_exchange` is awaiting ⇒ no edit.

## Decisions / not verified
- `idle`/`paused` remain non-terminal (existing approved policy in
  `OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS-IMPLEMENTATION-REPORT-20261127`: continue
  polling); no provider semantics invented. This is documented, not silently changed.
- Terminal completion vs newer prompt-success: newer prompt immediacy wins because it
  clears the lease and bumps generation; stale terminal completion is rejected.
- No live Telegram/OpenHands call, no Python 3.11 local run, no commit/push/PR/deploy.

## OHB2-AUTOMATIC-REFRESH-R01-R04-REMEDIATION (2026-11-28)

### Acceptance criteria
1. Refresh and screen-replacement edits for one Telegram message are serialized by
   `(chat_id, message_id)`; different messages remain independent.
2. Navigation invalidates the old refresh target before replacing its screen; if
   durable invalidation fails, the navigation fails closed (no new screen).
3. A direct/unleased `ConversationRefreshService.refresh` acquires a real lease and
   cannot edit or write schedule/cache after prompt-immediate, supersede, delete, or
   a newer target generation.
4. Long/split views are not tracked as refresh targets; a tracked view that grows
   past Telegram limits stops refresh instead of retrying or truncating, and a long
   replacement retires the old target.
5. Legacy `conversation_views` migration is transactional and keeps the newest row
   per message deterministically.

### Implementation
- `bot/message_edit.py`: per-message `asyncio.Lock` coordinator, reference-counted,
  cancellation-safe cleanup; process-wide accessor.
- `bot/refresh.py`: refresh edit under coordinator + final lease/generation check;
  unleased callers claim exactly one view; cache write guarded after CAS finish;
  long-view fail-closed behavior; bounded fail-closed invalidation retry.
- `bot/handlers.py`: all callback edits go through the coordinator; all navigation
  invalidation is awaited and locked before screen replacement.
- `bot/db.py`: removed unleased view write wrappers; exact-view claim; transient
  claimed marker; transactional legacy migration with newest-row winner.
- `docs/OPERATIONS_RUNBOOK.md`: lock ordering, fail-closed rules, long-view policy,
  migration and startup-only retention.
- `tests/test_automatic_refresh_r01_r04_remediation.py`: 22 regression tests covering
  races, failures, cancellation, unleased refresh, long views, cache guard and
  migration ordering.

### Verification
- Full Python: **4407 passed, 0 failed** (77 warnings).
- Focused refresh tests: **64 passed** (existing + new).
- Frontend: **272 passed, 0 failed**; `npm run lint` and `npm run build` pass.
- `pyflakes`: 0; Bandit High: 0; pip-audit: no known vulnerabilities;
  `git diff --check`: clean.
- No live Telegram/OpenHands calls, no push/PR/deploy.

---

## OHB2-F01-OPERATOR-RECOVERY-IMPLEMENTATION (2026-11-29) — DONE (محلي، غير منشور)

**الهدف:** تخطّي مشغّل صريح لتحديث تيليجرام فاشل واحد، مع حفظ دليل الفشل وحدّ الإقرار البادئي/المونوتوني.

**معايير القبول (متحقّقة):**
1. `operator_skipped` مؤهّل للإقرار؛ باقي فئات الفشل غير مؤهّلة (fail-closed). ✅
2. جدول `update_resolutions` إضافي فقط (`(update_id, action)` فريد)؛ مفيش ALTER على `update_failures`. ✅
3. `record_operator_skip` معاملة `BEGIN IMMEDIATE` واحدة: تحقّق + سجل + `processed_updates` أو rollback للاتنين. ✅
4. `/updates_skip <update_id> confirm <reason>` (مالك + محادثة خاصة + سبب ≤200 + confirm). ✅
5. `/updates_status` قراءة فقط (لا تلمس `update_failures`/`update_resolutions`/الحدّ). ✅
6. N1: `reason=NULL` مايمحوش سببًا محفوظًا (`COALESCE`). ✅
7. الحدّ يتقدّم عبر البادئة المؤهّلة بس؛ فشل سابق/لاحق لسه حاجز. ✅
8. الحسم حتمي (صف تدقيق واحد) وrestart-safe، وpost-commit crash ⇒ مفيش إعادة تنفيذ. ✅

**ملفات:**
- `bot/update_outcomes.py` — `OPERATOR_SKIPPED` + عضوية `_ACK_ELIGIBLE`.
- `bot/db.py` — `update_resolutions` + `idx_update_resolutions_once`؛ `record_operator_skip`؛
  `list_outstanding_update_failures`/`count_...`/`list_recent_update_resolutions`؛
  `COALESCE` في `mark_update_outcome` و`commit_batch_outcomes`؛ تصحيح docstring.
- `bot/handlers.py` — `updates_status`, `updates_skip`, محلّل/تحقّق السبب، HELP_TEXT.
- `bot/app.py` — تسجيل الأمرين + `BOT_COMMANDS`.
- `tests/test_f01_operator_recovery.py` — 53 اختبارًا.
- `tests/test_def011_fs_offload.py`, `tests/test_def011_a_option_b_limits.py` — عدّ الجداول 27→28.
- `docs/OPERATIONS_RUNBOOK.md` — §4 (28 جدول + سياسة الاحتفاظ)، §8 (الأمران + إجراء الاسترجاع).
- `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md` — مؤشّر في §28.4 + §v7.

**التحقّق:** `pytest -q` → 4527 passed / 0 failed / 77 warnings؛ `pyflakes` نظيف؛ `bandit -lll` → 0 High.

**قيود معروفة:** `partial_or_unknown` غير قابل للتخطّي اليدوي (OD-5). صف `processed_updates`
قديم بـ`outcome=NULL` هيُرفض تخطّيه (مقصود: `processed_updates` فيه الصف).

**Git:** فرع `main`، HEAD `1296e153…`. **مفيش commit/push/PR.** التغييرات في working tree فقط.

---

## OHB2-F01-L1-PARTIAL-UNKNOWN-OPERATOR-RECOVERY (2026-11-29) — DONE (محلي، غير منشور)

**القرار:** توسيع `/updates_skip` ليشمل `partial_or_unknown` بتحذير أقوى، مع بقاء كل ضوابط المالك.

**معايير القبول (متحقّقة):**
1. `partial_or_unknown` الوحيد المضاف؛ القائمة allow-list مغلقة (قيمة غريبة ⇒ `not_skippable`). ✅
2. العقد/التفويض/private/confirm/سبب ≤200/BEGIN IMMEDIATE/append-only/idempotency — بلا تغيير. ✅
3. تحذير عربي أقوى: أثر خارجي جزئي/مجهول محتمل، التخطّي بيمنع إعادة التنفيذ بس، مش بيثبت/بيلغي/بيسوّي. ✅
4. التكرار حتمي والقرار الأول غير قابل للتغيير. ✅
5. polling/offset/ACK-prefix/التراجع التلقائي/منع التخطّي التلقائي — بلا تغيير. ✅
6. Help + Runbook §8 + ADR §v8 (النصّ التاريخي محفوظ) محدّثين. ✅

**الملفات المعدّلة في هذه المهمة:**
- `bot/db.py` — `_SKIPPABLE_OUTCOMES` + `partial_or_unknown`.
- `bot/handlers.py` — فرع تحذير `PARTIAL_OR_UNKNOWN` + `_UPDATES_SKIP_USAGE` + `HELP_TEXT`.
- `tests/test_f01_operator_recovery.py` — 53→64 اختبارًا (استُبدل `test_skip_rejects_partial_or_unknown`).
- `docs/OPERATIONS_RUNBOOK.md` §8، `docs/proposals/…ADR.md` §v7.6 مؤشّر + §v8.

**التحقّق:** `pytest tests/test_f01_operator_recovery.py` → 64 passed. (الباقي في التقرير.)

**قيود:** L2 (صفوف `processed_updates.outcome=NULL`) **خارج النطاق** ولم يُعالَج.
«الانهيار/التزامن» مُحاكيان داخل العملية، مش kill حقيقي ولا تعدد عمليات.
التحذير بيظهر **مع** النتيجة (مش حوار تأكيد مزدوج)؛ كلمة `confirm` إلزامية زي ما هي.

**Git:** فرع `main`، HEAD `1296e153…` — **مفيش commit/push/PR/ref change.**

---

## OHB2-F01-L2-LEGACY-NULL-OUTCOME-OPERATOR-RECOVERY-IMPLEMENTATION (2026-11-29) — DONE (محلي، غير منشور)

**القرار:** تنفيذ D1–D6: مسار حسم منفصل لصفوف `processed_updates.outcome IS NULL` **بلا مسّ العمود**.

**معايير القبول (متحقّقة):**
1. `/updates_skip_legacy <id> confirm-legacy <reason>` — مالك + محادثة خاصة + سبب ≤200 + تأكيد حرفي. ✅
2. `processed_updates.outcome` بيفضل **NULL** (مفيش كتابة على الصف) — مُثبَت. ✅
3. قرار append-only في `update_resolutions` بـ`prior_outcome='legacy_null'`. ✅
4. D5: تصنيف `partial_or_unknown` → `legacy_null` مع حفظ السبب/التوقيت، idempotent، بلا توليد صف. ✅
5. D4: قسم legacy في `/updates_status` (عدد + أول 10) + توافق للصفوف غير القديمة. ✅
6. D6: `log.warning` عند الفتح بعدد الصفوف (رقم فقط). ✅
7. صف واحد/نداء، رفض غير القديم/المجهول/المحسوم، حتمية التكرار. ✅
8. عزل البادئة: فشل سابق لسه بيحجز. ✅
9. L1 و`_ACK_ELIGIBLE` ودلالات offset/الديدَب **بلا تغيير**. ✅
10. **مفيش replay** ولا نداء خارجي. ✅

**الملفات:**
- `bot/update_outcomes.py` — `LEGACY_NULL` (غير مؤهّل) + `_INELIGIBLE`.
- `bot/db.py` — `_legacy_resolution_in_txn`، `_legacy_outcome_in_txn`،
  `record_legacy_null_resolution`، `list_legacy_null_rows`، `count_legacy_null_rows`،
  `_classify_legacy_null_failures_nocommit`، `log_legacy_null_summary`؛
  `_outcome_in_txn`/`update_outcome` صاروا مدركين للقرار؛ `commit_batch_outcomes` بيتخطّى
  كتابة الصف القديم المحسوم.
- `bot/handlers.py` — `updates_skip_legacy`، `_parse_updates_skip_legacy_args`،
  `_UPDATES_SKIP_LEGACY_USAGE`، قسم legacy في `_updates_status_text`، HELP_TEXT.
- `bot/app.py` — تسجيل الأمر + `BOT_COMMANDS` + `db.log_legacy_null_summary()`.
- `tests/test_f01_l2_legacy_null_recovery.py` — 40+ اختبارًا (جديد).
- `docs/OPERATIONS_RUNBOOK.md` §8، `docs/proposals/…ADR.md` §v9، `docs/reviews/…-REPORT.md`.

**التحقّق:** 32/32 فحصًا على طبقة القاعدة عبر سكربت stdlib (pytest مش متاح في البيئة،
والتثبيت ممنوع). **مجموعة pytest الكاملة UNVERIFIED.**

**قيود:** الحدّ بيتقدّم في دورة الاستطلاع الجاية. التقليم ممكن يشيل الصف لاحقًا (الدليل
الدائم في `update_resolutions`). الانهيار/التزامن محاكاة داخل العملية.

**Git:** فرع `main`، HEAD `1296e153…` — **مفيش commit/push/PR/ref change.**

### OHB2-F01-L2-M1-CLASSIFICATION-PRESERVATION-REMEDIATION (2026-11-29) — DONE (محلي)

**العيب:** صف NULL + `update_failures='failed_permanent'` ⇒ `collect_outcomes` يرجّع
`legacy_null` ⇒ `commit_batch_outcomes` يمحو الفئة الحقيقية.
**الإصلاح:** `bot/db.py::_legacy_outcome_in_txn` بأسبقية: قرار مشغّل → فئة فشل حقيقية
مخزّنة → `legacy_null`. الفئات المشتقّة (`partial_or_unknown`, `legacy_null`) مايغلبوش.
**الأثر:** صفر على ACK/offset/`_ACK_ELIGIBLE`.
**اختبارات:** +5 دوال (6 حالات) في `tests/test_f01_l2_legacy_null_recovery.py` (43 دالة الآن)،
منها اختبار تكامل عبر `TelegramPoller.collect_outcomes` و`process_updates`.
**التحقّق:** 36/36 فحص stdlib + إثبات fail-before/pass-after. **pytest UNVERIFIED.**

### OHB2-F01-L2-CONSOLIDATED-CLOSURE-REMEDIATION (2026-11-29) — DONE (محلي، pytest غير متاح)

**A) عرض مكرّر في `/updates_status`:** `outstanding_only=True` بيستثني المحسوم (عليه قرار)
والصفوف القديمة (ليها قسمها) ⇒ كل معرّف مرة واحدة، وعدّاد فريد
`عدد المعلّق: N (فشل: X · قديم: Y)`، و«أول فشل» بيتعرض دايمًا.
**B) الحالة المحسومة بعد التقليم:** `_legacy_resolution_in_txn` بقى مستقل عن وجود الصف ⇒
`operator_skipped` محفوظ بعد التقليم/إعادة التشغيل، وحارس `commit_batch_outcomes` بيمنع
إعادة إنشاء الصف. الصف غير المحسوم المتقلّم بيرجع `None`.
**M1:** محفوظ (أسبقية الفئة الحقيقية).
**اختبارات:** 53 دالة في `tests/test_f01_l2_legacy_null_recovery.py` (+10 للأغلاط A/B).
**التحقّق:** compileall OK · 36/36 حزمة الانحدار · 29/29 مجس الإغلاق (بيشغّل جسم
`_updates_status_text` الحقيقي). **pytest UNVERIFIED** (غير مثبّت؛ `uv` موجود لكن استخدامه
هيحمّل اعتماديات ⇒ ممنوع).
**المراجعة المستقلة:** `INDEPENDENT_REVIEW_BLOCKED` (مفيش هوية مراجع منفصلة).

### OHB2-F01-L2-ACCEPTANCE-GATES-AND-FINAL-REVIEW (2026-11-30) — PARTIAL

**Phase 1 (pytest):** لا يوجد أي بيئة Python جاهزة: لا venv (`find -name pyvenv.cfg` = صفر)،
لا pytest في أي `site-packages`، لا conda/pyenv، `uv cache` = 36K بلا wheels،
`import telegram`/`import pytest` = ModuleNotFoundError. `.pytest_cache` و`.coverage`
من تشغيل قديم (2026-11-30 05:07، 4518 nodeid، `lastfailed={}`) **قبل** إنشاء ملف اختبارات
L2 ⇒ **صفر nodeid لـL2**. pytest **UNVERIFIED**.
**Phase 2:** أُضيف اختباران لعرض L1-skipped في `/updates_status` (كان ناقصًا فعلًا) ⇒ 55 دالة.
مُوفّق عدّ الملفات: التقرير السابق قال «7» وكان يقصد المعدّلة فقط، والقائمة كانت 8
(7 معدّلة + 1 جديد). **Phase 3:** `INDEPENDENT_REVIEW_BLOCKED` (لا هوية مراجع منفصلة).
**التحقّق:** compileall OK · 36/36 + 29/29 + 6/6 مجسات (الأخيرة بتشغّل جسم
`_updates_status_text` الحقيقي).

### OHB2-F02-F03-F05-F06-CONSOLIDATED-IMPLEMENTATION (2026-11-30) — DONE (local)

- **F-03:** `Database.deleted_conversation_ids()` — قراءة واحدة + ميزانية إعادة واحدة؛
  `handlers._without_deleted` و`web/services._without_deleted` بيستخدموها (مفيش نوم لكل شات،
  مفيش thread offload).
- **F-05:** `keyboards.callback_fits/conversation_callbacks_fit/skipped_long_id_items/
  long_id_fallback_text/long_id_fallback_menu` + حراسة في 5 بواني + ملاحظة مرئية في 8 مسارات.
  مفيش اقتطاع/هاش للمعرّف.
- **F-06:** توسيم DEPRECATED/TEST-ONLY لـ`_authorized_conversation`، `_deliver_outbox`،
  `outbox.deliver_outbox` (بلا حذف).
- **F-02:** `REVIEW_ENABLED=1` ⇒ `ConfigError` (fail-closed)، الافتراضي/0 كما هو.
- **اختبارات:** ملف جديد `tests/test_f02_f03_f05_f06_remediation.py` + تحديث
  `test_review_config.py`, `test_auto_reviews_db.py`, `test_handlers.py`,
  `test_conversation_deletion.py`.
- **pytest:** غير متاح محليًا (UNVERIFIED). مجس stdlib: **31/31**.
- **F-04:** لسه BLOCKED (دليل CI مطلوب).

#### متابعة: OHB2-F02-F03-F05-F06-REMAINING-GAPS-CLOSURE (2026-11-30)

- **F-03 آخر مسار نوم على الحلقة:** `bot/review/authorization.py:103` كان `is_deleted_with_retry`
  (نوم متزامن حتى 1.75ث) جوّه `OutboxWorker` (asyncio task). بقى `is_deleted` + الفشل
  يتحوّل `AUTHORIZATION_DATABASE_UNAVAILABLE(retryable=True)` وإعادة المحاولة على مستوى
  الـ outbox. مسح كامل: `time.sleep` فاضل **بس** في `bot/db.py` (القراءة الدفعية + الـretry helper).
- **F-05 تعطيل Mini App:** `long_id_fallback_text(..., mini_app_available=)` + نسخة نصية
  بلا `/app` (تذكر `/chat` + المعرّف الكامل). 10 مواضع في handlers بتمرّر
  `bool(_mini_app_url(context))`.
- **اختبارات:** +7 في `tests/test_f02_f03_f05_f06_remediation.py` (إجمالي 32)،
  وتحديث `tests/test_review_authorization_revalidation.py` (2 مواضع patch).
- **pytest:** لسه غير متاح (لا pytest/telegram/httpx). مجسّان stdlib: 31/31 و12/12.

### OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION (2026-11-30) — F-04 CLOSED (OWNER-ACCEPTED)

- **F-04 (سلسلة C: مصفوفة CI 3.11/3.13 + coverage ratchet): `CLOSED — OWNER-ACCEPTED` (2026-11-30).**
  تفويض المالك: إغلاق F-04 فقط استنادًا إلى التشغيل الأخضر. الدليل (فحص قراءة فقط، بلا rerun):
  - تشغيل `CI` رقم `46358191391` — `push` · `main` · `1296e15399d077aa355b0a23ad87a263c847996a` — **success**.
  - `Tests & lint (3.11)`: **4474 passed** · ratchet **PASS** (`baseline=14226/15980 → current=14208/15958`).
  - `Tests & lint (3.13)`: **4474 passed** · ratchet **PASS** (`baseline=14237/15980 → current=14219/15958`).
  - `Frontend tests (Node)`: success · artifact `coverage-json-py3.11-attempt1` (101,652 بايت، غير منتهٍ).
  - القيد السابق «BLOCKED (دليل CI مطلوب)» أعلاه يبقى كنص تاريخي؛ هذا السطر هو الحالة السارية.
- **QW-P18 (تصحيح سجل):** الكوميت المنشور `738f167` تشغيله `46346818540` = **failure** (2 failed, 4481 passed؛ ratchet **skipped**؛ 0 artifacts) ⇒ **لا يُوسم CI-VERIFIED**. أُصلح في `c0f4579` (run `46351932697` = success)؛ التشغيل الأخضر `46358191391` يخص `1296e15` فقط ولا يُبرّئ `738f167` بأثر رجعي.
- **`TimeoutError` في `test_f02_M1_anyio_fail_after_during_write`:** سباق تصميم اختبار — انتظار بدء خيط العامل كان **داخل** `anyio.fail_after(0.05)`؛ تحت حِمل الـrunner تنتهي النافذة قبل بدء الخيط ⇒ `TimeoutError`. أُصلح في `1296e15` بنقل الانتظار خارج النافذة (مهلة بدء `_F02_TIMEOUT`) وبدء نافذة الإلغاء بعد `entered`.
- **فرق 9 اختبارات (4483 → 4474):** +14 ملف جديد `tests/test_automatic_prompt_routing.py`؛ −5 `test_b06_file_routing.py`؛ −5 `test_f1_tombstone_enforcement.py` (حذف صف `reply` من `BOT_READ_HANDLERS`)؛ −7 `test_wp03_handler_outcome_and_send_guards.py` (حذف `reply_prompt` من `_DISPLAY_SITES`)؛ −3 `test_sw04_sw05_authz_upstream_and_delivery.py`؛ −1 لكل من `test_chat_command_last_accessed`، `test_manual_polling_handler_outcome_coverage`، `test_wp07_f1_notification_failure`؛ إعادة تسمية صافية في `test_batch_c_integration` و`test_wp07_atomic_state_outcome`.
- **لا pytest محليًا، لا تثبيت، لا CI rerun، لا commit/push.** التقرير: `docs/reviews/OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION-20261130.md`.

### OHB2-QWP18-OWNER-CLASSIFICATION-AND-PHASE1-TRACKER-RECONCILIATION (2026-11-30) — QW-P18 = PUBLISHED — NOT CI-VERIFIED AT ORIGINAL COMMIT

- **قرار المالك (2026-11-30):** التصنيف النهائي لـQW-P18 = **`PUBLISHED — NOT CI-VERIFIED AT ORIGINAL COMMIT; SUPERSEDED/FIXED BY c0f4579`**. لا تغيير على GitHub (refs/publication كما هي).
- **الكوميت المنشور:** `738f167c2f1eac047816e6aaa68f172b7167f61f` — `ci: add Python 3.11 coverage diagnostics`.
- **تشغيله الأصلي:** `46346818540` = **`failure`** — `2 failed, 4481 passed` على 3.13؛ 3.11 ملغى (fail-fast)؛ ratchet **skipped** في الطرفين؛ **0 artifacts**. السبب: `continue-on-error: true` عند `ci.yml:139` خالف اختبار الحارس `test_workflow_does_not_suppress_ratchet_failures`.
- **كوميت التصحيح/الاستبدال:** `c0f4579` — run `46351932697` = **`success`**.
- **تشغيل HEAD اللاحق:** `46358191391` @ `1296e15` = **`success`** — **يخص `1296e15` فقط ولا يُسند رجعيًا إلى `738f167`**.
- **السجل التاريخي:** `docs/reviews/OHB2-QW-P18-PUBLISH-P17-CI-DIAGNOSTICS-REPORT-20261130.md` (يحمل `CI_PENDING`) يُترك كما هو؛ هذا السطر هو التصنيف الساري.
- **تصنيف فرق الاختبارات التسعة:** `4483 → 4474` **مُفسَّر بالكامل** بفارق AST/parametrize الموثّق في تقرير `6c9dc82340a15df492543fd34fdbdead279cd2ee1ffa95eba795a3013682235b` (`OHB2-F04-OWNER-CLOSURE-…`): +14 ملف جديد، −5/−5/−7/−3/−1/−1/−1، وإعادة تسمية صافية ×2. التقدير الساكن `4480` مقابل المرصود `4483` و`4471` مقابل `4474` ⇒ **إزاحة ثابتة +3 عند الكوميتين لا تؤثر على الفرق −9**. **حالة: مُفسَّر — ليس عائقًا مفتوحًا.**
- **لا pytest محليًا (لا يوجد venv ولا pytest)، لا تثبيت، لا CI rerun، لا commit/push.**

### OHB2-QW-P0C-QUALITY-GATE-CHECKER (2026-11-30) — DONE (implementation, E1)

- **`tools/check_quality_gates.py`** — فاحص بوابات عقد QW-P0B: stdlib فقط، بلا كتابة/كاش/شبكة/أوامر خارجية، ويعمل من أي cwd (أو بـ`--root`).
- **البوابات:** G1 الست مراحل · G2 القوالب الأربعة + مرجعية العقد لها · G3 رابط العقد + «المراجعة الذاتية ليست مستقلة» + هوية منفصلة/قراءة فقط · G4 كل `python -m` وكل علم pytest في §1 معلن في `requirements*.txt` (أدوات النظام `node/gh/sh/pip` تُذكر ولا تُبوَّب) · G5 روابط `docs/quality/**` · G6 مفردات الحالة + تمييز `E6/E7/E8` + منع مفردات منافسة.
- **النتيجة على الشجرة الحالية:** **6/6 PASS**، exit 0، مخرجات ثابتة بين تشغيلين، 15 رابطًا محلولًا، 9 أدوات بايثون/12 توزيعة معلنة.
- **التحقق السلبي:** 10 حقن في نسخ مؤقتة (G1، G2×3، G3، G4×2، G5، G6×2) ⇒ exit 1 مع تشخيص `gate file:line` في كل حالة، والشجرة المفحوصة غير متغيرة (sha256 قبل/بعد).
- **التوصيل:** سطر استدعاء في `AGENTS.md` (كتلة Quality workflow) + `§11.1` في العقد (الغرض/البوابات/الاستدعاء/السلوك/الحدود).
- **لا pytest، لا تثبيت، لا CI، لا commit/push.** التقرير: `docs/reviews/OHB2-QW-P0C-QUALITY-GATE-CHECKER-20261130.md`.

### OHB2-PHASE1-ISOLATED-PYTEST-ENV-AND-128-TEST-VERIFICATION (2026-11-30) — DONE (verification executed; suite NOT green)

- **البيئة:** `.venv` داخل المستودع (Python 3.13.15، 98MB، مستثنى عبر `.gitignore:11 .venv/`، لا يظهر في `git status`) — مثبَّتة **فقط** من `requirements-dev.txt` (+`requirements.txt`) بنفس النسخ المثبَّتة. لا تعديل على أي ملف متطلبات/إعداد. `pytest-timeout` **غير معلن** ⇒ لم يُثبَّت (QW-P1 يحتاج تغييرًا مستقلًا).
- **الجرد:** 128 دالة اختبار ⇒ **166 node ID** (8 دوال مُعامَلة): `test_f01_l2` 55→65، `test_f01_operator_recovery` 41→64، `test_f02_f03_f05_f06` 32→37. لا تكرار.
- **المجموعات (تشغيل منفصل):** `f01_l2` = **64 passed, 1 failed** (exit 1) · `f01_operator_recovery` = **64 passed** (exit 0) · `f02_f03_f05_f06` = **37 passed, 3 errors** (exit 1). المجموع 165 passed / 1 failed / 3 errors، **0 skipped**.
- **الحزمة الكاملة:** `9 failed, 4634 passed, 77 warnings, 3 errors in 351.66s` (exit 1).
- **عيبان في الاختبارات نفسها:** (أ) `test_handler_non_legacy_points_to_skip` يزرع نتيجة `FAILED_PERMANENT` وهي **غير مؤهّلة** ⇒ تُكتب في `update_failures` فقط، والـhandler يقرأ `processed_updates` ⇒ `SKIP_UNKNOWN_UPDATE` (الكود مطابق للتوثيق `bot/db.py:5155-5161`). (ب) `_FlakyConn` بلا `close()` ⇒ انهيار teardown في `tests/conftest.py:56` (الأجساد نجحت).
- **8 إخفاقات في الحزمة الكاملة خارج الملفات الثلاثة = ارتداد من عمل الشجرة غير المُودَع:** F-03 (`deleted_conversation_ids` موجود في الشجرة فقط، وغير موجود في HEAD) يكسر 6 اختبارات عبر `bot/handlers.py:1232` و`bot/web/services.py:642` وتحقن `is_deleted`؛ وF-05 (تراجع المعرّفات الطويلة) يكسر اختبارَي `test_bot_file_browser` (`fbo:` مفقود). ملفات الاختبار نفسها **غير معدّلة**.
- **إسقاط ادّعاء سابق:** «F-02/F-03/F-05/F-06 DONE (local)» كان بـpytest غير متحقَّق؛ التحقق الآن يُظهر 8 إخفاقات قائمة.
- **pyflakes:** `0` ملاحظات على `bot/ automation/ tools/ main.py tests/` (exit 0).
- **لم يُشغَّل:** تغطية/ratchet، bandit/pip-audit، Python 3.11، الواجهة/Node. **لا commit/push/CI.** التقرير: `docs/reviews/OHB2-PHASE1-ISOLATED-PYTEST-ENV-AND-128-TEST-VERIFICATION-20261130.md`.

### OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION (2026-11-30) — DONE (local; E3 فقط)

- **النتيجة:** الحزمة الكاملة **4643 passed, 77 warnings, 0 failed, 0 errors, exit 0** (342.16s) — كانت `9 failed, 4634 passed, 3 errors`. كل الـ12 node ID الفاشلة/المتعثّرة أُعيد تشغيلها ⇒ **12 passed**. المجموعات الثلاث: **166/166 passed** (65+64+37).
- **F1 (عيب اختبار):** `test_handler_non_legacy_points_to_skip` كان بيزرع `FAILED_PERMANENT` (غير مؤهّلة ⇒ `update_failures` فقط) بينما الـhandler يقرأ `processed_updates` ⇒ صُحِّح البذر إلى `DURABLE_COMPLETED`؛ الادّعاء والكود كما هما.
- **F2 (عيب اختبار):** `_FlakyConn` بقى ينفّذ `close()` بتفويض للاتصال الحقيقي ⇒ لا مزيد من انهيار teardown في `conftest.py:56`.
- **F3 (6 إخفاقات — ارتداد أدوات اختبار ضد تغيير مصدري مقصود):** `deleted_conversation_ids` موجود في الشجرة فقط (غير موجود في HEAD) وموثّق كعمل F-03. حُدِّثت الأدوات المزيّفة/نقاط حقن الفشل إلى الواجهة الجديدة (`sw03` ثلاث فئات، `manual_polling`، `wp07_nav01`) — **بلا تغيير على asserts ولا على سلوك الإنتاج**.
- **F4 (إخفاقان — ارتداد إنتاج من دمج F-05):** `_conversation_actions_or_files` كان يعتمد على `ValueError` لم يبقَ قائمًا؛ صار يفحص `conversation_callbacks_fit` صراحةً ويرجّع `files_only_menu(files_cb)` فيحتفظ بزر `fbo:<token>` (`bot/handlers.py` +7/−1).
- **pyflakes:** `bot/ automation/ tools/ main.py tests/` ⇒ 0 ملاحظات (exit 0). التغطية/ratchet **لم تُشغَّل** (حماية `.coverage`: نفس sha256 `7fc8c08d…`)، و`.pytest_cache` لم تتغيّر.
- **حدود:** محلي فقط وغير مُودَع؛ لا CI (3.11 UNVERIFIED)، لا مراجعة مستقلة، لا قبول مالك، لا نشر. التقرير: `docs/reviews/OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION-20261130.md`.

### OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY (2026-11-30) — DONE (implementation + local verification)

- **السياسة:** `timeout = 60`، `timeout_method = thread` في `pytest.ini` (أبطأ اختبار مقاس **3.13s** ⇒ هامش ~19×؛ مفيش أي مؤشر استثناء لأن أقصى زمن = 5% من الحد). سياسة التحذيرات `error` + **ثلاثة** استثناءات محصورة بنص الرسالة وفئتها (starlette `testclient` ×2، `telegram.error` ×1) — ممنوع `ignore::DeprecationWarning` العام.
- **التبعية:** `pytest-timeout==2.4.0` مثبّتة في `requirements-dev.txt` ومثبَّتة **داخل `.venv` فقط** (host python: `ModuleNotFoundError`).
- **الدليل (E2):** مسبار خارجي أثبت القيم السارية، وأن تحذيرًا جديدًا (**UserWarning** أو **DeprecationWarning غير المدرَج**) **يفشل**، والمدرَج فقط يُفلتر؛ ومسبار مهلة `-o timeout=1` على اختبار نائم 5s أجهضه وطبع `Timeout` (exit 1).
- **E4:** الحزمة الكاملة **4643 passed، 0 warnings، exit 0** (353.22s) بعد أن كانت 77 تحذيرًا. **E1:** pyflakes 0 ملاحظات؛ `tools/check_quality_gates.py` ⇒ G1–G6 **PASS**.
- **عيب كشفته السياسة (وأُصلح من مصدره لا بالكتم):** `test_repeated_post_init_starts_single_watcher_and_notifier` كان بينادي `app.post_init` مباشرة ⇒ نداء حقيقي لـ`api.telegram.org`، و`Bot.shutdown()` يخرج فورًا بلا `initialize()` فيتسرّب socket ⇒ `PytestUnraisableExceptionWarning` صار خطأ. الإصلاح: تعطيل `bot.app._register_commands` داخل الاختبار (8 أسطر، بلا إضعاف أي assert). محاولة `app.bot.shutdown()` قيست وفشلت فأُزيلت.
- **متبقٍّ مُبلَّغ عنه لا مُصلَح:** ثلاثة اختبارات في `test_miniapp_integration.py` بتعمل اتصالات حقيقية لـ`app.all-hands.dev` (لم تسرّب حاليًا) ⇒ متابعة مقترحة `OHB2-TEST-NETWORK-ISOLATION`.
- **حدود:** محلي وغير مُودَع ⇒ CI (3.11/3.13) UNVERIFIED؛ لا مراجعة مستقلة، لا قبول مالك، لا نشر. `.coverage` بنفس sha256 `7fc8c08d…`. التقرير: `docs/reviews/OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY-20261130.md`.

### OHB2-TEST-NETWORK-ISOLATION (2026-11-30) — DONE (عزل اختبارات فقط، محلي)

- **النطاق المرخَّص:** ثلاثة اختبارات في `tests/test_miniapp_integration.py` فقط: `test_build_application_wires_mini_app_lifecycle`، `test_post_init_repeated_does_not_start_second_web_server`، `test_single_database_owner`.
- **السبب المُقاس:** `post_init` → `OpenHandsClient.search_conversations` → `GET https://app.all-hands.dev/api/v1/app-conversations/search?limit=50` → TCP إلى `34.44.63.36:443` (رصد `socket.connect`: 3 اتصالات، واحد لكل اختبار).
- **العزل:** `_OfflineOpenHandsClient` (نفس العميل الحقيقي) مع `httpx.MockTransport` يرد `{"items": [], "next_page_id": None}` على مسار البحث و`AssertionError` على أي مسار آخر + حارس `_assert_local_address` على `socket.socket.connect` يمنع أي عنوان غير محلي — كلاهما داخل fixture `offline_openhands` غير autouse، مطلوبة في الاختبارات الثلاثة فقط.
- **الدليل:** الثلاثة **3 passed**؛ رصد `socket.connect` ⇒ **0** اتصال غير محلي؛ مسبار خارجي (4 اختبارات) يثبت أن الحارس يرفض العنوان العام قبل أي حزمة وأن النقل يرفض أي مسار غير معروف؛ الملف كله 9 passed؛ الملف + `test_app.py` 21 passed؛ الحزمة الكاملة **4643 passed, 0 warnings, exit 0** (344.13s)؛ pyflakes exit 0؛ `git diff --check` نظيف.
- **Assertions:** لم تُحذف/تُخفَّف؛ كل الـ asserts الأصلية كما هي (+59/−3 في ملف واحد).
- **حدود:** لا تغيير في كود `bot/` أو `bot/web/` أو الواجهة أو أي اختبار آخر أو أي مانيفست؛ لا تثبيت/ترقية حزم؛ `.coverage` بنفس sha256 `7fc8c08d…`؛ `.pytest_cache` بنفس mtime؛ لا commit/push ⇒ CI **UNVERIFIED**.
- **متبقٍّ (ملاحظة فقط):** `_no_network` autouse داخل نفس الملف يعطّل نداءات تيليجرام لكل اختبارات الملف (سلوك سابق، خارج النطاق). التقرير: `docs/reviews/OHB2-TEST-NETWORK-ISOLATION-20261130.md`.

### OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE (2026-11-30) — DONE (محلي، بلا نشر) — بلوك لاحق يُصحّح حالة سابقة

**الطبيعة:** حزمة إغلاق محلية: دليل تغطية على الشجرة الحالية + بوابة G7 آلية + تحديث سجل الحالة. لا كود تطبيق، لا Mini App، لا تبعيات، لا CI، لا نشر، لا مراجعة مستقلة.

**A) دليل الاختبارات والتغطية (الشجرة الحالية، `.venv` فقط: Python 3.13.15، pytest 9.0.3، pytest-cov 7.1.0، pytest-timeout 2.4.0، coverage 7.18.0):**
- الاختيار: **4233** اختبارًا = كل الحزمة (4643) **مطروحًا منها 410** اختبارًا مستثنى بنطاق Mini App/frontend: `tests/test_miniapp_*.py` (17 ملفًا، بينها `test_miniapp_integration.py` كاملًا)، `tests/test_real_http_miniapp_download.py`، `tests/test_frontend_ops.py` (يشغّل `node --test` على `bot/web/static/ops.js`)، و`tests/frontend/`.
- الأمر: `.venv/bin/python -m pytest -q -p no:cacheprovider <20 ignore> --cov=bot --cov=main --cov-report=term --cov-report=json:/tmp/qw_closeout/coverage.json` مع `COVERAGE_FILE=/tmp/qw_closeout/.coverage-subset`.
- النتيجة: **4233 passed، 0 failed، 0 skipped، 0 errors، 0 warnings، exit 0، 355.04s**؛ **0 اتصال خارجي** (رصد `socket.connect` عبر plugin خارجي).
- الاختبارات الثلاثة المرخَّصة فقط من `test_miniapp_integration.py`: **3 passed**، **0 اتصال خارجي**.
- التغطية (خارج المستودع): **covered=13972 / statements=16308 = 85.68%**.
- **مقارنة ratchet: `NOT COMPARABLE`** — (1) اختيار الاختبارات مختلف (410 اختبارًا مستثنى وهي المصدر الأساسي لتغطية `bot/web/*`: `runner.py` 0%، `download.py` 29%، `app.py` 67%)، (2) شجرة المصدر تغيّرت عن baseline (`16308` مقابل `15980` statement). لأجل الشفافية فقط: عند هذا المقام يلزم 14530 سطرًا مغطّى لتحقيق النسبة الأساسية 14237/15980، والفارق 558 سطرًا. **لا يُدَّعى PASS ولا FAIL.**
- `pyflakes bot/ automation/ tools/ main.py tests/` ⇒ exit 0.

**B) البوابة G7 (`tools/check_quality_gates.py`):** تفرض سياسة QW-P1 حرفيًا: `timeout = 60`، `timeout_method = thread`، `filterwarnings` يبدأ بـ`error` مجرّد، و**ثلاثة** استثناءات موثّقة فقط بنصها وفئتها؛ وترفض العام (`ignore::DeprecationWarning`)، غير الموثّق، المكرّر، المعاد تصنيفه، والمقيَّد بوحدة. **G1–G7 PASS** على الشجرة الحقيقية (`quality gates: OK`، exit 0)؛ **التحكم السلبي** على نسخة `/tmp` أعطى `G7 FAIL` مع `pytest.ini:10` و`pytest.ini:20` وexit 1. الاختبارات: `tests/test_quality_gates_g7.py` (14 اختبارًا، منها إعداد صحيح على نسخة مؤقتة + 10 تحكمات سلبية). التوثيق: `docs/quality/QUALITY-WORKFLOW.md` §11.1 (صف G7) و§11.2 (جملة الربط).

**C) تصحيح سجلات الحالة (هذا البلوك يُلغي ما يسبقه في هذه النقاط فقط، والأسطر التاريخية تبقى كما هي):**
- **F-01 L2**: البلوك `OHB2-F01-L2-ACCEPTANCE-GATES-AND-FINAL-REVIEW (2026-11-30) — PARTIAL` كان سببه غياب بيئة pytest. **الآن: DONE** لمستوى التنفيذ والاختبارات المحلية (`E3`+`E4`) — `tests/test_f01_l2_legacy_null_recovery.py` + `tests/test_f01_operator_recovery.py` خضراء داخل الـ4233. يبقى `INDEPENDENT_REVIEW_BLOCKED` (لا هوية مراجع منفصلة) — **لا تُدَّعى مراجعة أو قبول**.
- **F-02/F-03/F-05/F-06**: مؤكَّدة بـ`E4` (4233 خضراء) فوق الأدلة السابقة؛ المرجع `docs/reviews/OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION-20261130.md` + `tests/test_f02_f03_f05_f06_remediation.py`.
- **F-07/F-08 (سلسلة A)**: التنفيذ والاختبارات مؤكَّدة (`tests/test_def011_review_remediation.py` داخل الـ4233). **`DEF-011` ككل يبقى PARTIAL** لأن `DEF-011-A` محجوب بقرار المالك (`D-12`/`OD-04`) — لا تغيير.
- **QW-P0B**: `DONE` توثيقًا (`E1`) — `docs/quality/QUALITY-WORKFLOW.md` + 4 قوالب + `AGENTS.md`؛ التقرير `docs/reviews/OHB2-QW-P0B-…-20261130.md`. **QW-P0C**: `DONE` (`E1`) — `tools/check_quality_gates.py`؛ التقرير `…QW-P0C-…`. **QW-P1**: `DONE` (`E2`+`E3`+`E4`) — `pytest.ini` + `pytest-timeout==2.4.0`؛ التقرير `…QW-P1-…`. **كلها غير منشورة (E8=0) وغير مراجَعة (E6=0).**
- **بيئة pytest المعزولة**: `DONE` — `docs/reviews/OHB2-PHASE1-ISOLATED-PYTEST-ENV-AND-128-TEST-VERIFICATION-20261130.md` (تجاوزها لاحقًا إصلاح الحزمة الحمراء).
- **إصلاح الحزمة الحمراء**: `DONE` — `docs/reviews/OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION-20261130.md` (E3 وقتها، وE4 الآن).
- **OHB2-TEST-NETWORK-ISOLATION**: `DONE` — `docs/reviews/OHB2-TEST-NETWORK-ISOLATION-20261130.md`؛ النطاق المرخَّص ثلاثة اختبارات فقط، والاستثناء **لم يتوسّع**.

**D) قرارات المالك والحواجز الخارجية — تبقى كما هي بلا تغيير:** `OD-01`/`OD-03` (`DEF-001`, `NEW-DEF-06`), `OD-02` (`WP-04` P2, `D-06`), `OD-04`/`D-12` (`DEF-006`, `DEF-011-A`), `O-5..O-7` (`DEF-010` P2), `OD-05` (`DEF-015/016`, `WP-10`, Stage B, `HOST-01/02`, SFTP, `H1`, `MT-2`), `R7 D-04` (schema v4), `PR #7` (merge/CI), `WP-03/D-05` + `FIND-02` (provenance). `PR #8/#9` تبقى `UNVERIFIED` (لا سجل محلي، ولا استعلام API).

**E) حدود:** لا CI (`E5`) على الشجرة المتسخة — شهادة `F-04` تخصّ `1296e15` فقط؛ لا مراجعة مستقلة (`E6`)، لا قبول مالك (`E7`)، لا نشر (`E8`). `.coverage` الأصلي لم يُلمَس (نفس sha256 `7fc8c08d…`)، و`.pytest_cache` بنفس mtime، والتغطية كُتبت خارج المستودع. التقرير: `docs/reviews/OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE-20261130.md`.

### OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION (2026-11-30) — DONE (محلي، بلا نشر)

**التفويض:** موافقة المالك على حزمة توصيات `OHB2-PHASE1-OWNER-DECISION-PACK` (5 بنود). لا يشمل: قبول WP-01، PR #7، أو أي commit/push/CI/نشر/OD-05.

- **OD-04 / DEF-006 = Option A (مُنفَّذ سابقًا في الشجرة، مُثبَّت الآن بالتوثيق):** `bot/app.py:105` `.concurrent_updates(False)` + تعليق يذكر قرار المالك 2026-11-30؛ `docs/OPERATIONS_RUNBOOK.md:252-254` مطابق؛ `tests/test_u04_concurrency.py:113-116` يثبت `max_concurrent_updates == 1`. لا إثبات سلامة مستقلّ مُدَّعى.
- **D-12 / DEF-011-A = Option A (توثيقيّ، بلا تغيير حدود):** ملاحظة صريحة في جدول حدود `bot/attachments.py:71-75` + اختبار `tests/test_d12_limits_semantics.py` (4 اختبارات) يثبّت الثلاثية (3 MiB / 3 MiB / 10) والنتيجة «ملف واحد بالحجم الكامل». `DEF-011` **يبقى PARTIAL** (A مغلق اتجاهيًّا، لكن بقية النطاق غير مكتملة/غير مراجَعة).
- **OD-02 = Option B (مُنفَّذ):** مسار `TextDocumentTooLargeError` في `bot/handlers.py` صار: إشعار ناجح ⇒ `mark_rejected_ineligible` (`rejected_ineligible` **مؤهّل**، نتيجة موجودة سابقًا في `bot/update_outcomes.py`)؛ فشل الإشعار ⇒ `mark_display_failed` (`failed_transient` غير مؤهّل). الفشل غير المتوقّع يبقى `failed_permanent` (حجر يدوي). **النطاق المشمول:** المسار الحتميّ واحد فقط (ملف `.txt` فوق سقف تيليجرام). **غير مُنفَّذ:** `/updates_status` و`/updates_skip` ومخطط التدقيق — تحتاج تفويضًا صريحًا (لم يُصرَّح بها في هذا الأمر، ولم تُختلق أوامر/جداول). شرط «فحص التخطّي قبل الإرسال» لا حامل له بعد ⇒ مسجَّل كشرط لأي تنفيذ لاحق.
- **DEF-010 P2 / O-1..O-7: BLOCKED (تحقّق قراءة فقط).** `grep callback_refs bot/` = **صفر**؛ تغيير WP-07 موجود في الشجرة **غير المُودَعة** فقط (`git diff HEAD -- bot/app.py` = 15+/3-)، و`origin/main == HEAD == 1296e15` ⇒ **O-7 غير محقَّق**. ما يفتحه: نشر WP-07 (commit+push+CI) + `OD-04` المُعتمد + `O-5`/`O-6`.
- **R7 D-04 (تصميم فقط):** `docs/decisions/OHB2-R7-D04-APPROVED-DESIGN-RECORD-20261130.md` — موافقة مشروطة على Schema v4، `AUTH-03 = A1`، `LIFECYCLE-04 = TTL قصير + إبطال صريح`، `INTEGRATION-05 = مؤجَّل`. **محجوب بقيمة واحدة:** مدة TTL بالثواني + تعريف حدث الإبطال غير موجودين في أي مصدر authoritative (`Schema-V4 pack:342,467`) ⇒ `BLOCKED_ON_VALUE`. **لا DDL ولا تكامل تطبيقي.**
- **التحقق:** 4252 passed / 0 failed / 0 warnings / 0 اتصال خارجي (اختيار غير Mini App، 342.93s) · المركّز 120 passed · `pyflakes` exit 0 · G1–G7 OK · `.coverage` نفس sha256 `7fc8c08d…` · `.pytest_cache` نفس mtime. **لا نشر ولا مراجعة مستقلة (E6=0) ولا قبول مالك (E7=0).** التقرير: `docs/reviews/OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION-20261130.md`.

### OHB2-PHASE1-OD02-SKIP-BEFORE-DISPATCH-INVARIANT (2026-11-30) — DONE (محلي، بلا نشر)

**الهدف:** الثابت الأول في OD-02 Option B — تحديث مسجّل `operator_skipped` نهائيًّا **مايتوزّعش** تاني.

- **التنفيذ:** `bot/polling.py::process_updates` بيفحص `_is_operator_skipped(update_id)` **قبل** `dispatch_and_wait`؛ القراءة عبر `db.update_outcome()` (نفس مصدر الحكم ونفس المعرّف المستخدم في `collect_outcomes`) ومقارنة بـ`update_outcomes.OPERATOR_SKIPPED` فقط. باقي الفئات (`failed_permanent`/`failed_transient`/`rejected_ineligible`/`partial_or_unknown`/None) سلوكها **بلا تغيير**.
- **لا سطح جديد:** لا أمر/route/جدول/فهرس/هجرة/حالة نتيجة جديدة، ولا تغيير في `record_operator_skip` أو قواعد الأهلية أو دلالات retry أو `callback_refs`.
- **سباق متبقٍّ (موثَّق في الكود):** تخطّي يُسجَّل **بعد** القراءة (نفس الدفعة) ⇒ التحديث يتوزّع مرة واحدة في الدورة الحالية؛ الحماية من الدورة التالية. لا ادّعاء حماية داخل الدفعة.
- **اختبارات (4 جديدة في `tests/test_f01_operator_recovery.py`):** عدم توزيع المتخطّى + تقدّم الحدّ · بقاء `failed_permanent` يتوزّع · بقاء `rejected_ineligible` يتوزّع · دفعة مختلطة `[11,12]` ⇒ يتوزّع 12 فقط والحدّ = 12.
- **التحقق:** الحزمة الكاملة غير Mini App **4256 passed / 0 failed / 0 اتصال خارجي** (309.39s) · `pyflakes`=0 · G1–G7 OK · `git diff --check` نظيف · `.coverage` sha256 `7fc8c08d…` و`.pytest_cache` mtime بلا تغيير.
- **ملاحظة سابقة للوجود:** تشغيل الملف **منفردًا** يظهر فشل `PytestUnraisableExceptionWarning` (event loop غير مغلق) ينتقل بين اختبارات مختلفة عند استثناء الاختبارات الجديدة (`-k`) ⇒ عيب عزل قائم في الملف، وليس من هذا التغيير؛ الحزمة الكاملة خضراء.
- **الحالة:** `E3`/`E4` فقط. **لا نشر، لا مراجعة مستقلة، لا قبول مالك.** التقرير: `docs/reviews/OHB2-PHASE1-OD02-SKIP-BEFORE-DISPATCH-INVARIANT-20261130.md`.

### OHB2-PHASE1-AUTHORITATIVE-STATUS-TRUTH-RECONCILIATION (2026-12-01) — DONE (توثيقي، بلا نشر)

**النوع:** توثيق فقط. لا كود/اختبارات/بوابات/تثبيت/نشر. التقرير المرجعي: `docs/reviews/OHB2-PHASE1-AUTHORITATIVE-STATUS-TRUTH-RECONCILIATION-20261201.md`.

**ادعاءات متقادمة (SUPERSEDED — تبقى كنص تاريخي، لا تُحذف ولا تُعاد كتابتها):**

1. **سطر ~6962** في بلوك `OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION`: «`/updates_status` و`/updates_skip` غير منفَّذة وتحتاج تفويضًا صريحًا» + «لا حامل لشرط فحص التخطّي قبل الإرسال». **SUPERSEDED:** الأوامر منفَّذة ومسجَّلة (`bot/app.py:74-76,168-171`، `bot/handlers.py:4337,4349,4427`، `docs/OPERATIONS_RUNBOOK.md:467-468`)، والثابت مُنفَّذ (`bot/polling.py:164-172,185-187`).
2. **الأسطر 6946 و5324-5327**: «`DEF-011` = PARTIAL بسبب حجب `D-12`/`OD-04`». **SUPERSEDED:** المحجوبان مُغلقان (D-12 Option A موثّق `bot/attachments.py:71-75`؛ OD-04 Option A منفَّذ `bot/app.py:107`) ⇒ الحالة السارية **`DEF-011 = REVIEW-PENDING`** (اكتمال تنفيذ، مراجعة مستقلة لازمة).
3. **حزمة القرارات `OHB2-PHASE1-OWNER-DECISION-PACK`** (بند «سطح التخطّي غير موجود»): **SUPERSEDED** بنفس الدليل.

**الحالة السارية (مختصرة):** `OD-01`/`OD-03` = قرار مالك 2026-11-22 (غير معاد فتحه) · `OD-04` = DONE-LOCAL / `WP-07` = PUBLICATION-BLOCKED · `D-12`/`DEF-011-A` = DONE-DOCUMENTATION · `OD-02` = DONE-LOCAL مع حدود موثَّقة (لا حماية داخل نفس الدفعة) · `DEF-011` = REVIEW-PENDING · `O-1..O-7`/`callback_refs` = PUBLICATION-BLOCKED (بوابة `O-7`) · R7 `D-04` = OWNER-VALUE-REQUIRED · `WP-01` = DONE-LOCAL + OWNER-ACCEPTANCE-PENDING · `E5` = PUBLICATION-BLOCKED · `E6` = REVIEW-PENDING · `QW-P18` = NOT-CI-VERIFIED-AT-ORIGINAL-COMMIT · `PR #7` = UNVERIFIED-REMOTE / PUBLICATION-BLOCKED.

**الحواجز القائمة:** قيمة مالك (TTL بالثواني + تعريف حدث الإبطال) · تفويض نشر (commit/push/CI) · مراجعة مستقلة Phase 2 · قبول مالك · بنود خارجية (`OD-05`, `WP-03/D-05`, `FIND-02`).

**لم يُنفَّذ هنا:** pytest/تغطية/pyflakes/G1–G7 (G5 = NOT RUN: لا خيار gate منفرد في `tools/check_quality_gates.py:622-626`، ونطاقه لا يشمل ملفات هذه المهمة). **Phase 1 غير مقبولة وغير منشورة.**

### OHB2-PHASE1-DEF010-WP2A-INTEGRATED-IMPLEMENTATION-AND-VALIDATION (2026-12-02) — DONE-LOCAL (بلا نشر)

**الهدف:** تنفيذ WP-2A كاملًا: إصدار/استهلاك مراجع `status:{ref}` بدل `status:{cid}`، مع ترحيل كل fixtures الاختبارية وF-03.

- **الإنتاج:** `bot/keyboards.py` (`refs: Callable[[str], str] | None`، إصدار `status` فقط، حذف الزر عند `CallbackRefCapacityExhausted`) · `bot/handlers.py` (`_ref_issuer(context, cid, tg)`، `_consume_ref` بمعاملة self-wrapped + `now=time.time()`، تمييز OWNER/SCOPE عن MISSING/EXPIRED/CONSUMED/RACED، تمرير `refs=` و`telegram_id=update.effective_user.id` في كل مواقع العرض) · `bot/refresh.py` (`_ref_issuer` من `db.issue_callback_ref` + تطبيع `status:*` في `view_fingerprint`).
- **الاختبارات:** إعادة قياس inventory قبل التعديل: كان لا يزال **19 موضعًا خامًا في 5 ملفات** (خطة سابقة كانت رحّلت الباقي من أصل 40/14)؛ تم ترحيلها كلها إلى `tests/cb_refs.status_payload`. إجمالي diff الاختبارات يحذف **37 سطرًا** يحمل `status:c1`/`status:A`/`f"status:{CID}"` في **13 ملفًا** (بعض الأسطر تحمل أكثر من موضع). أُضيف F-03 fixture + اختبارات جديدة: إصدار المرجع، حذف الزر عند السعة، missing/replay/owner/scope/expired، وعدم استدعاء upstream، وتطبيع fingerprint، وإصدار refresh.
- **التحقق:** `.venv/bin/python -m pytest -q` ⇒ **4710 passed / 0 failed** (406.96s) · `--cov=bot --cov=main` ⇒ 89% (14711/16490، أعلى من baseline 14237/15980) · `pyflakes` exit 0 · `node --test tests/frontend/*.test.js` ⇒ 272 pass · `bandit` High=0 · `pip-audit` no known vulnerabilities · `tools/check_quality_gates.py` G1–G7 OK.
- **ملاحظة بيئة:** التشغيل بـ`/usr/local/bin/python` (deps في user-site) يفشل اختبار `test_documented_manifest_is_import_sufficient` لأن الاختبار يعزل `HOME`; التشغيل داخل `.venv` (المُثبَّت من `requirements-dev.txt`) يمرّ. ليس عيبًا في الشجرة.
- **الحالة:** E0–E4 + بوابات محلية فقط. **لا commit/push/PR/CI/مراجعة مستقلة/قبول مالك/نشر.** الملفات المعدّلة 19 (3 إنتاج + 16 اختبار/مساعد).

### OHB2-PHASE1-DEF010-WP2A-INTEGRATED-IMPLEMENTATION-AND-VALIDATION (2026-12-02) — DONE-LOCAL (بلا نشر)

**الهدف:** إغلاق WP-2A (Status refs) والتحقق منه داخل الشجرة، مع إكمال WP-2B (Cost refs) ضمن نفس التسليم المتكامل للعائلة.

- **Baseline:** الفرع `openhands-workspace-W5myGSFrpne5YO2xFy4vF` · HEAD `222bd46` · لا upstream · نقطة WP-2A غير المودعة 19 ملفًا · الحالة الحالية 21 ملفًا (أُضيف `test_cb_refs_helper.py` و`test_sw04_sw05…`) · `git diff --shortstat = 21 files, 700+/89-` تراكمي · `.coverage`/`coverage.json`/`.pytest_cache` regenerated ومتجاهلة.
- **Inventory:** لا توجد fixtures خام `status:<cid>` مباشرة بعد WP-2A؛ المتبقي تأكيدات سلبية/`refs=None`. Cost: 31 موضعًا خامًا في 11 ملفًا؛ حُوّلت fixtures الـhandlers إلى `tests.cb_refs.cost_payload`، والمتبقي markers/prefix/negative/fail-closed.
- **الإنتاج:** `bot/keyboards.py` يصدر `cost:{ref}` مع حذف الزر عند `CallbackRefCapacityExhausted` لكل زر على حدة · `bot/handlers.py::show_cost` يستهلك `cost:` قبل أي تفويض/upstream · `bot/refresh.py` يطبّع `cost:*` في fingerprint · كل مواقع العرض الخمسة تمرّر `refs=` و`telegram_id=update.effective_user.id`.
- **الاختبارات:** أُضيفت تغطية Cost (keyboard/64B/missing/raw fail-closed/replay/RACED via SQLite trigger/owner/scope/expired/per-button capacity/refresh/fingerprint) وتحديث عدد refs في refresh إلى 2؛ كل تأكيدات Status القائمة محفوظة.
- **التحقق:** focused 17 ملفًا ⇒ **610 passed** · الحزمة الكاملة `.venv/bin/python -m pytest -q` ⇒ **4722 passed / 0 failed** (407.72s) · التغطية **14727/16507 = 89.2167%** وratchet **PASS** (baseline 14237/15980) · `pyflakes`=0 · `git diff --check`=0 · G1–G7 OK · frontend **272 passed** · `bandit` High=0 · `pip_audit` no known vulnerabilities.
- **حدود:** Python 3.11 غير متاح (UNVERIFIED) · لا CI/E5 · `INDEPENDENT_REVIEW_BLOCKED` (لا هوية منفصلة) · لا قبول مالك/E7 · لا نشر/E8 · لا commit/push.
- **التقرير:** `docs/reviews/OHB2-PHASE1-DEF010-WP2A-INTEGRATED-IMPLEMENTATION-AND-VALIDATION-20261202.md`.

### OHB2-PHASE1-DEF010-WP2C-COPY-REF-ISSUANCE-AND-MIGRATION (2026-12-02) — DONE-LOCAL (بلا نشر)

**الهدف:** ترحيل كولباك Copy من `copy:{conversation_id}` الخام إلى `copy:{ref}` أحادي الاستخدام ومقيّد بالملكية والنطاق، مع استهلاك قبل أي تفويض/upstream.

- **Baseline:** الفرع `openhands-workspace-W5myGSFrpne5YO2xFy4vF` · HEAD `222bd46` · لا upstream · staged=0 · unstaged=24 · untracked=1 (تقرير WP-2A الموجود مسبقًا؛ صار 2 بعد إضافة تقرير WP-2C) · deleted=0 · ignored=11 · `git diff --shortstat = 24 files, 994+/118-` تراكمي (WP-2A/B/C وليس WP-2C فقط) · `.coverage`/`coverage.json`/`.pytest_cache` regenerated ومتجاهلة.
- **Inventory:** التقرير السابق 40 موضعًا/14 ملفًا؛ grep مباشر على HEAD = 45/12 لأنّه يشمل تأكيدات البناء/prefix/negative. بعد الترحيل: 44/11، وكلها مقصودة (builder `refs=None`، markers تُوسَّع إلى refs، اختبار raw fail-closed، والمساعد `tests/cb_refs.py`) — لا fixture خام يصل إلى `copy_reply`.
- **الإنتاج:** `bot/keyboards.py` يصدر `copy:{ref}` عبر `refs("copy")` ويحذف زر Copy فقط عند `CallbackRefCapacityExhausted` (بلا صف فارغ) · `bot/handlers.py::copy_reply` يستهلك `copy:` قبل `_authorized_conversation_status` وقبل `_get_exchange` · `bot/refresh.py` يطبّع `copy:*` في fingerprint · كل مواقع العرض الخمسة تمرّر `refs=` و`telegram_id=update.effective_user.id`.
- **الاختبارات:** أُضيف `tests/cb_refs.copy_payload` وتُرحّلت fixtures Copy في 8 ملفات؛ أُضيفت تغطية keyboard/64B/missing/raw fail-closed/replay/RACED via SQLite trigger/owner/scope/expired/per-button capacity/empty-row/refresh/fingerprint، مع إبقاء كل تأكيدات Status/Cost.
- **التحقق:** focused 38 + 314 + 70 · الحزمة الكاملة `.venv/bin/python -m pytest -q` ⇒ **4733 passed / 0 failed** (401.58s) · التغطية **14739/16519 = 89.2245%** وratchet **PASS** (baseline 14237/15980) · `pyflakes`=0 · `git diff --check`=0 · G1–G7 OK · frontend **272 passed** · `bandit` High=0 · `pip_audit` no known vulnerabilities.
- **حدود:** Python 3.11 غير متاح (UNVERIFIED) · لا CI/E5 · `INDEPENDENT_REVIEW_BLOCKED` (لا هوية منفصلة) · لا قبول مالك/E7 · لا نشر/E8 · لا commit/push.
- **التقرير:** `docs/reviews/OHB2-PHASE1-DEF010-WP2C-COPY-REF-ISSUANCE-AND-MIGRATION-20261202.md`.

### OHB2-PHASE1-DEF010-WP2D-FULL-REF-ISSUANCE-AND-MIGRATION (2026-12-02) — DONE-LOCAL (بلا نشر)

**الهدف:** ترحيل كولباك «عرض كامل» من `full:{conversation_id}` الخام إلى `full:{ref}` أحادي الاستخدام، مقيّد بالملكية والنطاق، ويُستهلك قبل أي تفويض/upstream؛ مع إبقاء Status/Cost/Copy/TXT كما هي.

- **Baseline:** الفرع `openhands-workspace-W5myGSFrpne5YO2xFy4vF` · HEAD `222bd46` · لا upstream · staged=0 · modified=24 · untracked=2 · deleted=0 · ignored=11 · `git diff --shortstat = 24 files, 1291+/128-` تراكمي (WP-2A/B/C/D وليس WP-2D فقط) · `.coverage` (61440B) و`coverage.json` (871688B) و`.pytest_cache` (mtime 21:09:16) محفوظة بلا لمس: التشغيل بـ`-p no:cacheprovider` و`COVERAGE_FILE=/tmp/wp2d/.coverage`.
- **Inventory:** مرجع المهمة 40 موضعًا/14 ملفًا. القياس الدقيق على HEAD بـ`full:` = **31/13** (3 إنتاجية + 28 اختبارية/11 ملفًا؛ يشمل `as full` false positive وتأكيدات builder/prefix). بعد الترحيل = **43/13** (4 إنتاجية + 39 اختبارية/11 ملفًا): 2 helper + 11 marker تُوسَّع وقت التشغيل + 3 حالات سلبية مقصودة (missing/raw/wrong-scope) + 23 تأكيدات/routing/fingerprint. **لا fixture خام يصل إلى `full_reply`.**
- **الإنتاج:** `bot/keyboards.py` يصدر `full:{ref}` عبر `refs("full")` ويحذف زر Full فقط عند `CallbackRefCapacityExhausted` (بلا صف فارغ) مع إبقاء fallback الخام عند `refs=None` · `bot/handlers.py::full_reply` يستهلك `full:` قبل `_authorized_conversation_status` وقبل `_get_exchange` · `bot/refresh.py` يطبّع `full:*` في fingerprint · كل مواقع العرض تمرّر `refs=` و`telegram_id=update.effective_user.id` (لا `tg=42` ولا `update_id`).
- **الاختبارات:** أُضيف `tests/cb_refs.full_payload`؛ رُحّلت fixtures Full في `test_stage2`, `test_wp03`, `test_f1`, `test_sw07`, `test_b06`, `test_reply_txt_file_button`, `test_handlers`؛ أُضيفت تغطية keyboard/64B/owner-bound/capacity/empty-row/missing/raw fail-closed/replay/RACED/owner/scope/expired/refresh/fingerprint.
- **التحقق:** focused **186 + 185 + 89 + 118 + 10 + 9 + 110 (WP-2A Status regression) passed** · الحزمة الآمنة غير Mini App (20 ignore) ⇒ **4336 passed / 0 failed / 0 skipped / 0 warnings** (336.50s) · collect-only **4336** · تغطية **14169/16529 = 85.7221%** معلوماتية **NOT COMPARABLE** (Mini App مستثنى + الشجرة تغيّرت؛ لا ادّعاء ratchet) · `pyflakes`=0 · `git diff --check`=0 · G1–G7 OK · frontend **272 passed** · `bandit` High=0 · `pip_audit` no known vulnerabilities.
- **حدود:** Python 3.13.15 فقط (3.11 UNVERIFIED) · لا CI/E5 · `INDEPENDENT_REVIEW_BLOCKED` (لا هوية منفصلة) · لا قبول مالك/E7 · لا نشر/E8 · لا commit/push.
- **التقرير:** `docs/reviews/OHB2-PHASE1-DEF010-WP2D-FULL-REF-ISSUANCE-AND-MIGRATION-20261202.md`.

### OHB2-PHASE1-DEF010-WP2E-TXT-REF-ISSUANCE-AND-MIGRATION (2026-12-02) — DONE-LOCAL (بلا نشر)

**Goal:** ترحيل TXT فقط من `txt:{conversation_id}` الخام إلى `txt:{ref}` أحادي الاستخدام، مع استهلاك قبل التفويض/الاسترجاع/الملف/upstream، وحفظ Status/Cost/Copy/Full/Watch/Files.

**Acceptance criteria (local E0–E4):**
1. `conversation_actions` يصدر `txt:{ref}` عبر `refs("txt")`، ويحذف زر TXT فقط عند `CallbackRefCapacityExhausted` بلا صف فارغ.
2. `send_reply_txt` يستهلك TXT ref قبل `_authorized_conversation_status` وقبل `_get_exchange`/`send_text_document`.
3. الملكية من `update.effective_user.id` في الإصدار والاستهلاك، بلا `tg=42`/`update_id`/cid كبديل.
4. MISSING/EXPIRED/CONSUMED/RACED/owner/scope/raw legacy كلها fail-closed بلا مستند أو upstream.
5. refresh/fingerprint يطبّع `txt:*` لأن TXT يُصدَر في لوحات refresh.
6. كل fixtures TXT التنفيذية تُرحّل إلى `txt_payload` runtime، وStatus/Cost/Copy/Full/Watch/Files تبقى خضراء.

**Baseline audit (before edits):**
- Repo `/workspace/project/OpenHandBot` · branch `openhands-workspace-W5myGSFrpne5YO2xFy4vF` · HEAD `222bd46cb0388ec0f3b4cd6997d8314ab6b17c98` · upstream none.
- staged=0 · modified=24 · untracked=3 (WP-2A/C/D reports) · deleted=0 · ignored=11 · `git diff --shortstat = 24 files, 1303+/128-` cumulative.
- Preserved: `.coverage` 61,440B (mtime 22:40:45) · `coverage.json` 871,688B (22:06:30) · `.pytest_cache` mtime 21:09:16 · `.venv` present. No cleaning/normalization.
- Rev 3 spec exists at `docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md` (73,028B); §6.2 order, §10.2 producers/consumers, §16.3 TXT scope confirmed.
- TXT inventory before: bot 4 lines/3 files (2 production issuer/registry, 1 handler docstring, 1 registration) + test 46 lines/7 files. Actual production consumer is `send_reply_txt` raw `q.data.split(":",1)[1]` (no literal `txt:` on that line).
- Production TXT is emitted by `conversation_actions` whenever `has_reply=True`; refresh calls it with `refs=self._ref_issuer(target)`, so TXT is emitted during refresh and must join fingerprint normalization.
- Classification: executable fixtures in `test_reply_txt_file_button.py` (direct), `test_manual_polling_handler_outcome_coverage.py` (2), `test_sw04_sw05...` (1), `test_wp03...` (6); builder `refs=None` assertions in `test_keyboards.py` (5), `test_automatic_prompt_routing.py` (1), `test_remove_chat_forwarding_and_cancel.py` (1); intentional raw/missing negative in `test_reply_txt_file_button.py` (invalid id).
- Design is unambiguous and reuses existing `refs`/`_consume_ref`/`callback_refs`; no schema/config/dependency/lifecycle change required.

**Result / evidence:**
- Production: `bot/keyboards.py` TXT issuance + per-button capacity; `bot/handlers.py` consumes `txt:` before auth/exchange/document; `bot/refresh.py` normalizes `txt:*`.
- Tests: `tests/cb_refs.txt_payload`; keyboard issuance/capacity/64B; handler missing/expired/replay/RACED/owner/scope/raw/wrong-conversation/no-upstream; refresh counts 4/5 and fingerprint; AST proof all production builder calls pass `refs=`.
- Inventory after: bot 5 lines/3 files; tests 42 lines/8 files. No raw fixture reaches `send_reply_txt` except intentional fail-closed negatives.
- Verification: focused **282 passed** (21.61s) · adjacent **378 passed** (37.78s) · full safe suite with exactly 20 Mini App/frontend ignores ⇒ **4350 passed, 0 failed, 0 skipped, 0 warnings** (336.74s) · collect **4350** · coverage **14181/16541 = 85.7324%** informational NOT COMPARABLE · pyflakes=0 · gates G1–G7 OK · diff-check=0 · node **272 passed** · bandit High severity=0 · pip-audit clean.
- Final: staged=0 · modified=24 (cumulative) · untracked=4 reports · deleted=0 · ignored=11 · `shortstat=24 files, 1615+/157-` cumulative · no commits.
- Limits: Python 3.13.15 only (3.11 UNVERIFIED) · no CI/E5 · `INDEPENDENT_REVIEW_BLOCKED` · no owner acceptance/E7 · no publication/E8.
- Report: `docs/reviews/OHB2-PHASE1-DEF010-WP2E-TXT-REF-ISSUANCE-AND-MIGRATION-20261202.md`.

- Report SHA-256: `ce4f4e5ffe4fd06365a85fe9846ccebff5e8f680592251ef9f95f548527dce1d`

## OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR (2026-12-11) — FINALIZATION (جاري الإنهاء محليًا، بلا نشر)

**Goal:** إغلاق أعمال `OHB2-REMOVE-MINI-APP-COMPLETELY` (197 اختبار فاشل، توثيق تشغيلي قديم، تبعيتين غير مستخدمتين) بدون إرجاع أي وظيفة Mini App أو كسر مسار البوت.

**Acceptance criteria (قابلة للتحقق):**
1. كل إخفاقات الـ197 مصنّفة ومُعالجة أو محذوفة مع مبرر (لا skips/xfails عامة).
2. الحزمة الكاملة تعطي صفر فشل على الشجرة الحالية.
3. صفر مراجع تنفيذية نشطة لـ Mini App في `bot/`, `main.py`, `tests/`, `automation/`, `tools/`, `.github/`.
4. التوثيق التشغيلي محدَّث، والتبعيات `starlette`/`uvicorn` مزالة مع الحفاظ على `anyio`.
5. لا `DROP TABLE`، لا ترحيل هدّام، لا stage/commit/push/CI/deploy، لا لمس `.env`.

**Plan / done:**
- استُعيد الـbaseline بالضبط: `197 failed, 4096 passed, 1 skipped in 842.73s`.
- حُذفت 5 موديولات اختبار خاصة بطبقة HTTP فقط؛ أُعيد كتابة `test_a2_cost_numeric.py` (26 حالة) و`test_aud04_pagination_bounds.py` (4 حواجز DB)؛ صُلحت 21 موديولًا و13 fixture.
- نُقل عقد الملكية (watch owner/null-owner) إلى `tests/test_handlers.py`؛ أُضيفت حماية `/app` في نصوص البديل.
- تُنظّفت التعليقات/المستندات: 8 مستندات + `QUALITY-WORKFLOW` §11.2 + 4 بقايا اكتشفها التدقيق النهائي.
- أُزيلت `starlette`/`uvicorn` من `requirements.txt`, `pytest.ini`, `tools/check_quality_gates.py`, `start.sh`, وخطوة `node --test` من `ci.yml`/`verify.yml` (مع الإبقاء على بناء/فحص scaffold الواجهة).
- تدقيق متبقٍ: ACTIVE=0؛ HISTORICAL = `docs/reviews|audits|decisions|proposals|design`, `docs/OHB2_*`, `.agent/PROGRESS.md`, `.env` (خامل)، `f02-review.yml`؛ FALSE POSITIVE = وسم `OHB2-MINIAPP` (حذف بعيد)، `/app-conversations` (API OpenHands)، سلسلة `run_in_threadpool` داخل fixture نصي.
- فحوص ثابتة: `pyflakes` rc=0 · `tools/check_quality_gates.py` rc=0 (G1–G7) · `git diff --check` rc=0 · `compileall` rc=0 · collect=4160 · `bandit -lll` rc=0 · `pip-audit` rc=0 ("No known vulnerabilities found") · `npm run build`/`lint` rc=0 · فحص استيراد 25 وحدة `bot.*` = 0 فشل.
- الحالة النهائية: staged=0 · deleted=69 · modified=69 · untracked=1 (التقرير) · HEAD `e3315814932a32b0746939ea4373f6983d1ac464` على `main` · `138 files changed, 400 insertions(+), 23190 deletions(-)`.

**Next:** انتظار نتيجة الحزمة الكاملة النهائية/كتابة §9–§10 في التقرير/تحديث الحكم النهائي. Notion BLOCKED (لا أداة/توكن/CLI).

**Known issues:** Notion uninstrumented · CI (E5) لم يُشغَّل · Python 3.13 غير متاح محليًا · `web_sessions` ما زال موجودًا في قواعد قديمة (خامل، بلا حذف) · لا مراجعة مستقلة/قبول مالك/نشر.

**Assumptions:** حُذفت موديولات HTTP بدل ترحيلها لأن منتج状态码 لم يعد موجودًا؛ لم يُلمس `.env` (أسرار)؛ لم يُلمس `f02-review.yml` (سجل تاريخي)؛ لم يُسقط `web_sessions`.

**Working commands:** `.venv/bin/python -m pytest -q --tb=line -rf` · `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` · `python3 tools/check_quality_gates.py` · `git diff --check` · `.venv/bin/python -m pip_audit -r requirements-dev.txt` · `.venv/bin/python -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613`.

**Final update (2026-12-11):** الحزمة النهائية على الشجرة الحالية `4159 passed, 1 skipped in 1216.37s`, `EXITCODE=0` (صفر فشل، تغطية 88%) · regression بوتية مركّزة `1082 passed in 302.90s`, `EXITCODE=0` · صفر `skip/xfail` مُضافة. الحكم **`PARTIAL`** محليًا لأن تحديث صفحة Notion «قائمة» ما حصلش (لا أداة/توكن/CLI) وباقي E5–E8. التقرير: `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md`.

## OHB2-WATCH-TERMINAL-STATE-HANDLING (2026-12-11)

**Status:** `PARTIAL` — code fix and focused/full local tests are implemented; Notion update is
blocked because no Notion token/CLI/MCP is available, and no independent reviewer is available.

**Baseline:** branch `agent/watch-terminal-state-handling` (created from dirty `main` without
discarding pre-existing Termux-spike changes) · HEAD `e6fe46d2e72a20894e3ad678ae39048875209396` ·
upstream `origin/main` at the same commit · pre-existing modified files preserved.

**Root cause:** `watch_conversation` always called `add_watched_and_record_outcome(...,
get_status(conv), ...)`. For an already-terminal conversation this stored the terminal value in
`watched.last_state`; the legacy watcher only notifies when `is_terminal(state)` and
`not is_terminal(w.last_state)`, so no transition was ever observed and the row stayed silent.

**Fix:** `watch_conversation` now checks the authoritative `bot.messages.is_terminal()` after
authorization. For a terminal conversation it records an `EXPLICITLY_IGNORED` update outcome,
returns an immediate state-specific message, and creates no watch row. Non-terminal conversations
still use the existing atomic `add_watched_and_record_outcome` path with `new_lifecycle=False`;
automatic prompt-submission watches are untouched. If registration returns false, the handler no
longer claims success. A non-terminal snapshot persisted before a concurrent terminal transition
keeps a non-terminal `last_state`, so the next watcher tick observes and delivers the transition.

**Tests:** `tests/test_watch_terminal_state_handling.py` (17 tests) covers finished/error/stuck/
cancelled/canceled/waiting_for_confirmation/sandbox_error, non-terminal registration, repeated
presses, lookup failure, registration false, concurrent transition, no duplicate notification, and
message distinction. `tests/test_f03_watch_conversation_status_normalization.py` updated for the
new terminal behavior. Focused suite: 56 passed. Full suite: 4209 passed, 1 unrelated environment failure
(`test_deploy_manifest` cannot import the user-site `telegram` package in its isolated temp HOME). No production API or Telegram call was made.

**Independent review:** `INDEPENDENT_REVIEW_NOT_ESTABLISHED` (no separate identity/session).
**Notion:** `NOTION_BLOCKED` (no token/CLI/MCP). **Git:** no commit, push, merge, PR, or deployment.

## OHB2-WATCH-EXISTING-ROW-RACE-FIX (2026-12-11)

**Status:** `PARTIAL` — code fix, regression tests, and local verification are complete; Notion
update is blocked because no Notion token/CLI/MCP is available.

**Baseline:** branch `agent/watch-terminal-state-handling` · HEAD
`e6fe46d2e72a20894e3ad678ae39048875209396` · no upstream for the branch · pre-existing Termux
changes preserved.

**Root cause (F-01):** `watch_conversation` read a non-terminal snapshot, awaited authorization,
then registered with `new_lifecycle=False`. If the Watcher completed and removed the existing row
during that await, the handler's `INSERT` recreated it with the stale `last_state`, causing a
second terminal notification on the next tick.

**Invariant:** before authorization, the handler captures the current watch lifecycle
(`watch_seq`). Registration is a compare-and-swap inside the existing `BEGIN IMMEDIATE`
transaction: if a watch existed, the row must still exist with the same `watch_seq`; otherwise no
write occurs. For an existing active watch, `last_state` is not overwritten by the stale snapshot.
A new watch with no prior lifecycle still inserts normally.

**Files changed:**
- `bot/handlers.py`: capture lifecycle, conditional registration, accurate stale-race message.
- `bot/db.py`: optional `expected_watch_seq`/`require_existing` CAS guard in
  `add_watched_and_record_outcome`; no schema migration.
- `tests/test_watch_terminal_state_handling.py`: deterministic race, lifecycle replacement,
  newer-state preservation, and existing-watch tests.
- `README.md`: behavior note.
- `.agent/PROGRESS.md`: this record.

**Verification:**
- Before-fix regression test failed with `assert True is False` (`db.is_watched` recreated).
- New tests: `21 passed`.
- Focused watch suite: `60 passed, 117 deselected`.
- DB atomicity + watcher/retry suites: `208 passed`.
- Automatic prompt-submission tests: `3 passed`.
- Full suite: `4213 passed, 1 failed, 60 subtests passed`; only
  `tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` fails due
  `telegram` user-site isolation (temporary `HOME`), unrelated to this diff.
- `pyflakes`, `compileall`, `git diff --check`, and `tools/check_quality_gates.py` all exit 0.

**Notion:** `NOTION_BLOCKED` (no token/CLI/MCP). **Git:** no commit, push, merge, PR, or deployment.

## OHB2-WATCH-PENDING-EVENT-ORIGINAL-LIFECYCLE-CAS-REMEDIATION (2026-12-11)

**Status:** `PARTIAL` — code, migration, regression tests, mutation control, full suite, and
quality gates are complete. Notion update is blocked (no token/CLI/MCP). No Git mutation.

**Baseline:** branch `main` · HEAD/main/origin/main
`6bbf9fb98094494e54e9abad8bda348068cb6573` · clean worktree before edits. Per task instruction,
no branch switch/create and no commit/push/merge/PR/deploy.

**Root cause (F4):** `notification_inbox` had no lifecycle identity. Pending recovery captured
`get_watch_snapshot()` after retrieval, so an event created under lifecycle A was validated
against lifecycle B when B already existed, allowing B's `notification_state` to be overwritten.

**Design:** Add nullable `origin_watch_seq` and `origin_watch_generation` to inbox rows. Watcher
events persist `w.watch_seq`/`w.generation` at creation; Notifier proactive events persist
`(None, 0)` because they are created only for unwatched conversations. Recovery uses the stored
origin identity, never the current watch snapshot. `NULL` generation is legacy/untrusted and
fails closed. CAS remains inside `BEGIN IMMEDIATE`; an origin lifecycle that ended with exactly
one generation bump and no current watch may settle to prevent duplicate proactive notifications.
A rewatch or any later generation is rejected.

**Files changed:**
- `bot/db.py`: inbox schema/migration, `InboxItem` fields, insert/select mapping, origin-aware CAS,
  fail-closed legacy generation, and the just-ended-origin exception.
- `bot/watcher.py`: persist origin at event creation; recover origin from the event.
- `bot/notifier.py`: persist `(None, 0)` for proactive unwatched events; recover origin from the event.
- `docs/NOTIFICATIONS.md`: lifecycle-origin contract, legacy fail-closed behavior, additive migration.
- `tests/test_watcher_owner_delivery_cas.py`: 11 new regression tests (original F4 reproduction,
  Watcher/Notifier parity, same seq/newer generation, different seq, valid current, retry,
  cross-lifecycle events, legacy row, migration, just-ended, and B-removed rejection).
- `.agent/PROGRESS.md`: this record.

**Verification:**
- Before-fix probe: lifecycle A event retrieved after lifecycle B existed wrote
  `notified_status=finished` over B's `running` state.
- After-fix probe: same scenario left `notified_status=running`, `updated_at=B-state`, and B watched.
- New F4 file: 33 passed.
- Pending/inbox focused matrix: 362 passed.
- Full suite (Python 3.13.15): 4282 passed, 60 subtests passed.
- Coverage: 13287/14988 = 88.6509%; baseline 12905/14570 = 88.5724%; ratchet PASS.
- Mutation control (unguarded CAS): 18 failed / 15 passed.
- `py_compile`, `pyflakes`, Bandit (`-lll -s B613`, High=0), quality gates, `git diff --check`:
  all exit 0.
- Python 3.11: UNVERIFIED (not installed); local results are 3.13 only, not CI.

**Remaining risks:** Send-before-write race remains documented; `_notify` still intentionally
sends an old lifecycle's final report in the documented case. Legacy rows are delivered but do
not mutate notification state. Notion entry not appended.

**Notion:** `NOTION_BLOCKED` (all Notion token variables unset). **Git:** no commit, push, merge,
PR, or deployment. **Independent review:** not claimed.

## OHB2-WATCH-NOTIFIER-PRIMARY-PATH-LIFECYCLE-CAS-REMEDIATION (2026-12-14)

**Status:** `PARTIAL` — F4-01 code and regression coverage are complete and verified locally.
Notion is blocked (no token/CLI/MCP). No Git mutation.

**Baseline:** branch `main` · HEAD/main/origin/main
`6bbf9fb98094494e54e9abad8bda348068cb6573` · six pre-existing modified unstaged files ·
diff SHA-256 `fc8b58e863cd7984d90ffd740eb0b7bfa1f6a309694f8ea9a7ba88708ef28c60`.

**F4-01 root cause:** `Notifier._process` awaited `send_long`, then wrote a durable
`notifier_pending` marker and called `reconcile_notifier_pending`; reconciliation called
`record_notification_sent` directly, without validating the linked inbox event's original
`origin_watch_seq`/`origin_watch_generation` or `transition_seq`. A watch created during the
send await could have its `notification_state` overwritten.

**Correction:** extracted
`Database._notification_state_write_is_current_nocommit(...)` and reused it in
`record_notification_sent_if_current` and `reconcile_notifier_pending`. Reconciliation now
reads the linked inbox event inside `BEGIN IMMEDIATE`, validates its original lifecycle and
transition, and only then writes `notification_state`. On rejection it marks the event
`delivered` (Telegram accepted it), clears the marker, and does not write state. A legacy
marker without an event is treated as `(None, 0)` and checked exactly.

**Files changed:** `bot/db.py` (CAS helper + guarded reconciliation), `docs/NOTIFICATIONS.md`
(F4-01 contract, F4-02 delete/tombstone nuance, F4-04 non-transition key limitation),
`tests/test_watcher_owner_delivery_cas.py` (7 new tests: actual `Notifier._process` race,
legitimate proactive, Watcher producer origin, stale transition, stale watch sequence,
stale generation, legacy marker). `.agent/PROGRESS.md` (this record).

**Verification:**
- Pre-fix actual `Notifier._process` probe: B `running/B-state` became `finished/t`; event
  `delivered` with origin `(None, 0)`.
- Post-fix same probe: B stayed `running/B-state`; event `delivered`; marker cleared.
- F4 file: 40 passed.
- Focused notifier/inbox/watcher matrix: 369 passed.
- Full suite (Python 3.13.15): 4289 passed, 60 subtests passed.
- Coverage: 13308/15012 = 88.6491%; required 13297; ratchet PASS.
- Mutation negative control (old unguarded reconciliation): key regression failed; full F4
  file 5 failed / 35 passed.
- `py_compile`, `pyflakes`, Bandit (`-lll -s B613`, High=0), quality gates, `git diff --check`:
  all exit 0.
- Python 3.11: UNVERIFIED (not installed); CI: NOT RUN.

**F4-02 disposition:** documented, not expanded. `delete_conversation` advances generation
without a watch, so `generation + 1` alone is not proof; deletion supersedes pending events,
deletes `notification_state`, and writes a tombstone in the same transaction, so it cannot
write newer state. **F4-04 disposition:** documented as a known non-transition event-key
duplicate/audit limitation; no unrelated key redesign.

**Remaining risks:** Telegram has no idempotency key; delivery is at-least-once. On CAS
rejection the event is marked delivered but state is not written; the next cycle can process
the newer transition. Notion entry not appended.

**Notion:** `NOTION_BLOCKED` (all `NOTION*` env names unset, no CLI/MCP). **Git:** no branch
switch/create, stage, commit, push, merge, PR, deploy, reset, clean, or stash.

## OHB2-WATCH-NOTIFIER-REJECTED-RECONCILIATION-EARLY-RETURN (2026-12-14)

**Status:** `PARTIAL` — code, regression, and verification are complete; Notion is blocked.

**Goal:** stop `Notifier._process` after a pre-existing `notifier_pending` marker is rejected
by lifecycle CAS, so it cannot enter snapshot/`is_watched`/`upsert_notification_state` and
overwrite watch B.

**Baseline:** branch `main`; HEAD/main/origin/main
`6bbf9fb98094494e54e9abad8bda348068cb6573`; six modified unstaged files; diff SHA-256
`7f05686cf8c8cf526bf400d099b38de008e4a41f1df18ac5db1229c548aa38cb`.

**Root cause:** `reconcile_notifier_pending` returned `None` both for “no marker” and
“rejected marker”; `_process` continued after a rejection and its watched-conversation
branch wrote the observed status via unguarded `upsert_notification_state`.

**Fix:** added `NotifierReconcileOutcome(had_marker, persisted, recorded_state)` and
`reconcile_notifier_pending_outcome()`. The outcome wrapper calls the existing
`reconcile_notifier_pending` (preserving monkeypatch compatibility) and `_process` returns
immediately when `pending` existed but `persisted` is false. Successful reconciliation and
the no-marker path are unchanged; CAS transaction boundaries are unchanged.

**Regression:** `test_notifier_rejected_pending_reconciliation_stops_before_watched_snapshot`
uses actual `Notifier._process` + real SQLite, pre-existing marker + watch B
`running/B-state`; asserts watch identity/state unchanged, no send, event delivered, marker
cleared. Mutation control (forced continuation) fails this test with `finished != running`.
Outcome contract test covers no marker / success / rejection.

**Verification (Python 3.13.15):**
- New regression: passed.
- F4 file: 42 passed.
- Focused matrix: 371 passed.
- Full suite: 4291 passed, 60 subtests.
- Coverage: 13319/15023 = 88.6574%; required 13307; ratchet PASS.
- Mutation: key test 1 failed; full F4 file 2 failed / 40 passed.
- py_compile, pyflakes, Bandit (High=0), quality gates, `git diff --check`: exit 0.
- Python 3.11: UNVERIFIED (not installed); CI: NOT RUN.

**Git:** no branch switch/create, stage, commit, push, merge, PR, deploy, reset, clean, or
stash. Six modified unstaged files remain.

**Notion:** `NOTION_BLOCKED` (no `NOTION*` env, no CLI/MCP); complete entry prepared.
**Next:** read-only pre-commit review of the new diff; then separate branch/CI if approved.

## OHB2-WATCH-NOTIFIER-OUTCOME-ATOMICITY-AND-SINGLE-OWNER-HARDENING (2026-12-14)

**Status:** `PARTIAL` — M-01/M-02 implementation and verification are complete; Notion is blocked.

**Baseline:** branch `main`; HEAD/main/origin/main
`6bbf9fb98094494e54e9abad8bda348068cb6573`; six modified unstaged files; diff SHA-256
`81e38fe5463da7270b86ffe3bfa5c9a6a8008d011e27ba4db43ae36fe0dc70cc`.

**M-01:** moved marker read, linked-event/origin/transition validation, decision, state
write, inbox delivery mark, and marker delete into one
`_reconcile_notifier_pending_atomic()` `BEGIN IMMEDIATE` transaction. The outcome now
reports `had_marker` from that transaction; `reconcile_notifier_pending()` remains the
compatible `str | None` wrapper. No nested transaction; rollback retains the marker and
propagates the exception. `_process` keeps the rejected-marker early return.

**M-02:** verified one `Database` (`bot/app.py:114`), one `Notifier` (`bot/app.py:378`),
`concurrent_updates(False)` (`bot/app.py:110`), sequential `tick`/`_process`, one SQLite
connection, and the sole production `set_notifier_pending` caller in
`bot/notifier.py:711`. Added construction/idempotence, sequential-tick, no-await critical
section, and single-marker-writer regression tests. Documented that multi-process or
multi-writer operation is unsupported and needs a snapshot-write CAS or ownership redesign.

**Tests added/updated:** `tests/test_watcher_owner_delivery_cas.py` (two-connection
transaction lock, no-pre-read guard, rollback/retry, strengthened outcome test);
`tests/test_notifier.py` (sequential tick, no-await source guard, single writer);
`tests/test_app.py` (one DB/Notifier/Watcher and idempotent post_init); test failure
injection updated to the new atomic method in `test_notifier.py`/`test_batch3r_fix.py`.

**Verification (Python 3.13.15):**
- F4 file: 45 passed.
- Focused matrix: 155 passed.
- Full suite: 4298 passed, 60 subtests passed.
- Coverage: 13321/15024 = 88.6648%; required 13307; ratchet PASS.
- `py_compile`, `pyflakes`, Bandit (`-lll -s B613`, High=0), quality gates, `git diff --check`: exit 0.
- Mutation: old pre-read outcome fails the no-pre-read guard; exact early-return removal
  fails the F4 key test (F4 file: 1 failed / 44 passed).
- Python 3.11: UNVERIFIED (not installed); CI: NOT RUN.

**Git:** no branch switch/create, stage, commit, push, merge, PR, deploy, reset, clean, or
stash. Existing user changes preserved.

**Notion:** `NOTION_BLOCKED` (no `NOTION*` env, no CLI/MCP); complete entry prepared.
**Next:** owner/independent review of the atomic outcome and single-owner tests; CI on a
separate authorized step.

## 2026-12-11 — Remove Watcher / manual follow-ups

**Branch:** `main` (fast-forwarded from `agent/remove-watcher`). Commit `d9db7e0`; pushed to `origin/main`.

**Goal:** remove the Watcher feature end to end: polling loop, watch/unwatch handlers and
buttons, watch lifecycle schema, notifier ownership coupling, and all feature tests/docs.
Keep the notifier and outbox behavior intact.

**Acceptance criteria**
1. `bot/watcher.py` and all imports/usages are gone; app starts/stops only existing workers.
2. No `watch:`/`unwatch:`/`watched:` handlers, keyboards, callback scopes or tests remain.
3. Notifier still delivers proactive transitions, recovers pending events, and respects
   notifications-disabled and tombstone guards.
4. Conversation deletion removes the legacy ownership row and `add_watched` cannot
   resurrect a tombstoned conversation unless explicitly re-engaged.
5. Full pytest, pyflakes, quality gates and security checks pass; coverage baseline is
   re-measured and documented.

**Changes**
- Deleted `bot/watcher.py`; removed app construction/start/stop and notifier owner-delivery
  wiring; removed watch handlers, keyboards, callback scopes and config/env/docs.
- Removed `watch_lifecycles` and unused Watcher-only `watched` columns/migrations.
- Kept the legacy read-only `watched` ownership row for the disabled review subsystem;
  deletion now deletes the row; `list_watched` hides tombstoned rows.
- Notifier: restored proactive pending-event recovery after the Watcher removal.
- Tests: deleted Watcher-only suites and removed watch assertions from mixed suites.

**Verification**
- `python -m pytest -q` → **3837 passed, 60 subtests passed**.
- Python 3.11.18 (uv venv): same 3837 passed; coverage 12231/13926.
- Python 3.13.15 coverage: 12246/13926 (87.9362%).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` → exit 0.
- `python3 tools/check_quality_gates.py` → exit 0.
- `bandit -r ... -lll -s B613` → exit 0 (High 0); `pip_audit -r requirements-dev.txt` → no known vulnerabilities.
- `node --test tests/frontend/*.test.js` → no frontend test directory (trivial 0 tests).
- `docs/quality/COVERAGE-BASELINE.md` re-baselined for the removed Watcher code on both
  Python versions.

**Known impact / not verified**
- The disabled review subsystem still authorizes through legacy `watched.chat_id`; no
  production path creates new watch rows, so review remains limited to existing legacy rows.
- Committed and pushed to `origin/main`; no PR/deploy; independent review and CI are not run.

---

# PROGRESS — OHB2-FILE-SENDING-SECURITY-HARDENING (2026-12-11)

## Status
`DONE` — تنفيذ وتحقّق محلي كامل. `E5` CI و`E6` مراجعة مستقلة و`E7` قبول المالك
و`E8` رفع حي: **UNVERIFIED / INDEPENDENT_REVIEW_BLOCKED** (غير متاحة في هذه الجلسة).

## Stage 1 — Task intake and requirements contract
| Field | Value |
|---|---|
| Task ID | `OHB2-FILE-SENDING-SECURITY-HARDENING` |
| Type | security hardening + integration (attachments → outbox → Agent Server) |
| Requested by | owner (استكمال مسار إرسال الملفات بعد قبول المخاطرة) |
| Objective | إغلاق F-01..F-09: allowlist صريحة، منع SSRF/rebinding قدر الإمكان، عدم تسريب المفتاح، سلامة staging، عزل الدفعات، دورة حياة terminal، الحذف أثناء الرفع، الفشل المغلق، والاختبارات/التوثيق. |
| In scope | `bot/agent_files.py`, `bot/config.py`, `bot/app.py`, `bot/outbox.py`, `bot/attachments.py`, `bot/db.py`, `.env.example`, `README.md`, `docs/OPERATIONS_RUNBOOK.md`, اختبارات Python. |
| Out of scope | PR/push/merge، نشر، رفع حي إلى Agent Server، تغيير معماري، إضافة اعتماديات، تعديلات frontend. |

### Baseline Git state
- Repo: `/workspace/project/OpenHandBot`; branch: `main`; HEAD: `add69fb1ffe0230330ac7a0104240fa56c6df936`.
- Working tree: 13 modified + 1 untracked (كلها من هذه المهمة)؛ `git diff --stat` = 13 files changed, 519 insertions(+), 84 deletions(-).
- لا تغييرات مستخدم أُعيدت أو حُذفت.

### Acceptance criteria
| # | Criterion | Evidence class |
|---|---|---|
| 1 | لا رفع بلا `AGENT_SERVER_HOST_ALLOWLIST` صريحة؛ مطابقة تامة أو `.suffix` للمضيفات الفرعية فقط؛ لا لاحقة افتراضية؛ الإعداد يفشل عند التفعيل بلا قائمة. | E1+E2+E3 |
| 2 | رفض المضيفات/العناوين الداخلية والغامضة (IP مختصر/بديل، loopback، private، link-local، reserved، Unicode/underscore)، ورفض إجابة DNS غير عامة أو فارغة أو فاشلة. | E3 |
| 3 | لا `Authorization`، لا متابعة redirects، ولا تسريب للمفتاح/الـ URL في رسائل الخطأ. | E3 |
| 4 | staging يُقرأ بحجم + SHA-256 مخزّن؛ استبدال ملف بنفس الحجم يُرفض. | E3 |
| 5 | رفض دفعة مرفقات من محادثة أخرى؛ trigger يعكس sent/unknown/failed/discarded إلى delivered/uncertain/failed. | E3 |
| 6 | حذف الشات أثناء الرفع يمنع إرسال البرومت؛ فشل رفع جزئي عابر لا يرسل برومت؛ فشل إرسال غامض بعد الرفع لا يُعاد تلقائيًّا. | E3 |
| 7 | غياب المفتاح/الـ allowlist/البصمة يفشل مغلقًا بلا رفع وبلا إرسال. | E3 |
| 8 | full pytest + coverage ratchet + pyflakes + compile + bandit + pip-audit + quality gates تنجح. | E1+E3+E4 |

## Stage 2 — Design and impact map
- **F-01:** `parse_host_allowlist`/`host_allowed` في `agent_files.py`؛ `Config.agent_server_host_allowlist`؛ تمريرها من `app.py` إلى `OutboxWorker` ثم `_post_claimed`.
- **F-02:** `_validate_host` يرفض IP غير العام والأشكال الرقمية الغامضة والمضيفات المحجوزة؛ `resolve_public_addresses` يتحقق من كل إجابة DNS؛ إعادة التحقق قبل كل رفع.
- **F-03:** `httpx.AsyncClient(follow_redirects=False, trust_env=False)`؛ هيدر واحد فقط `X-Session-API-Key`؛ رسائل أخطاء ثابتة بلا URL/مفتاح.
- **F-04:** `content_sha256` في `attachment_items` (schema + migration)، `_sha256_path` أثناء التخزين، `StagingStore.read(expected_sha256=...)`.
- **F-05/F-06:** `attachment_batch_id` موجود؛ التحقق من تطابق المحادثة؛ trigger terminal mirroring.
- **F-07:** فحص الحذف بعد الرفع وقبل CAS الإرسال؛ transient upload → `_retry_pre_cas` بلا برومت؛ unknown بعد CAS لا يُعاد.
- **F-08:** غياب المفتاح/الـ allowlist/البصمة → `AgentAccessError`/`AgentUploadError` permanent → `failed` بلا إرسال.
- **F-09:** اختبارات أمنية جديدة + تحديث توقعات schema/offload inventory + توثيق.
- **Rejected alternatives:** افتراض لاحقة `all-hands.dev` (لا دليل ملكية)؛ الاعتماد على URL من رسالة تيليجرام؛ تخطي DNS check؛ إعادة الإرسال بعد CAS (يكسر at-most-once)؛ تخزين المفتاح أو طباعته.
- **Risk tier:** High (schema/outbox/auth/secrets)، Medium (config)، Low (docs).

## Stage 3 — Test-first implementation
- أُضيف `tests/test_agent_files_security.py` (83 اختبارًا/حالة) يغطي F-01..F-09 ومسارات الأخطاء.
- حُدّثت `tests/test_agent_files.py` للتوقيع الجديد + بصمة المحتوى.
- حُدّثت `tests/test_attachment_batch_schema.py` لعمود `content_sha256`.
- حُدّث `tests/test_db_thread_affinity.py` بقصد لإضافة موقع DNS offload الجديد.
- أُضيفت اختبارات `bot/config.py` للأسرار/repr والفروع المتبقية.

## Stage 4 — Risk-based verification
| # | Criterion | Class | What ran | Result |
|---|---|---|---|---|
| 1 | allowlist/config | E1+E2+E3 | `tests/test_agent_files_security.py`, `tests/test_config.py` | PASS |
| 2 | SSRF/DNS | E3 | security tests + probes | PASS |
| 3 | credentials/redirects | E3 | `test_redirect_is_not_followed_and_key_is_not_forwarded`, `test_upload_error_does_not_echo_key_or_url` | PASS |
| 4 | staging SHA-256 | E3 | `test_staging_read_rejects_same_size_replacement`, `test_staging_store_records_hash` | PASS |
| 5 | isolation/trigger | E3 | `test_outbox_rejects_batch_from_another_conversation`, `test_outbox_trigger_mirrors_terminal_states` | PASS |
| 6 | lifecycle | E3 | `test_chat_deleted_during_upload_is_not_sent`, `test_partial_upload_transient_error_retries_without_prompt`, `test_uncertain_send_after_upload_is_not_retried` | PASS |
| 7 | fail closed | E3 | `test_missing_hash_fails_closed_without_upload`, `test_missing_allowlist_fails_closed_without_upload`, `test_session_key_unavailable_on_later_read_fails_closed` | PASS |
| 8 | full/static/gates | E1+E3+E4 | commands below | PASS |

```text
$ python -m pytest -q
3305 passed, 60 subtests passed in 353.09s

$ python -m pytest -q --cov=bot --cov=main --cov-report=term --cov-report=json:coverage.json
TOTAL 9656 statements, 1046 missed, 89% (8610 covered)
coverage ratchet: current=8610/9656 (8916 bp) >= baseline=8307/9321 (8912 bp) → PASS

$ python -m pyflakes bot/ automation/ tools/ main.py tests/
PYFLAKES:0

$ python -m compileall -q bot automation tools main.py
COMPILE:0

$ python -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613
BANDIT:0

$ python -m pip_audit -r requirements-dev.txt
No known vulnerabilities found

$ python3 tools/check_quality_gates.py
quality gates: OK

$ git diff --check
DIFFCHECK:0
```

## Stage 5 — Code quality / self-review
- أُزيلت فروع دفاعية غير قابلة للوصول (path length/normalisation بعد تحقق المكوّنات) لتقليل التعقيد وتغطية أفضل.
- لا debug/temp/TODO، لا أسرار، لا اعتماديات جديدة، ولا تغيير سلوك خارج النطاق.
- self-review فقط (E0/E1)؛ ليس مراجعة مستقلة.

## Stage 6 — Delivery gate
- **E5 CI:** `UNVERIFIED` — لم يُشغَّل push/CI في هذه الجلسة.
- **E6 independent review:** `INDEPENDENT_REVIEW_BLOCKED` — لا هوية مراجع منفصلة.
- **E7 owner acceptance:** `UNVERIFIED`.
- **E8 live upload:** `UNVERIFIED` — لم يُجرَ اتصال إنتاجي.
- **Residual risks:** DNS rebinding غير مُزال نهائيًّا (التحقق قبل الاتصال فقط)؛ فشل رفع جزئي قد يترك ملفات بعيدة يتيمة؛ الرفع ليس exactly-once؛ الصفوف القديمة بلا `content_sha256` تفشل مغلقًا وتحتاج إعادة رفع.

## Changed-file manifest
| Path | Change |
|---|---|
| `bot/agent_files.py` | allowlist، DNS validation/recheck، URL/host hardening، upload resolver، إزالة فروع ميتة. |
| `bot/config.py` | `agent_server_host_allowlist` + إلزامه عند تفعيل الرفع البعيد. |
| `bot/app.py` | تمرير allowlist إلى `OutboxWorker`. |
| `bot/outbox.py` | تمرير allowlist/resolver، فشل مغلق عند غيابها، DNS offload، SHA-256 read. |
| `bot/attachments.py` | `_sha256_path`، `content_sha256` عبر التخزين، `read(expected_sha256=...)`. |
| `bot/db.py` | عمود `content_sha256` + migration + تمريره في insert/update/row mapping. |
| `.env.example`, `README.md`, `docs/OPERATIONS_RUNBOOK.md` | توثيق allowlist والحدود الأمنية. |
| `tests/test_agent_files.py` | تحديث توقيع discovery/upload + hash. |
| `tests/test_agent_files_security.py` | اختبارات F-01..F-09 ومسارات الأخطاء. |
| `tests/test_attachment_batch_schema.py`, `tests/test_db_thread_affinity.py`, `tests/test_config.py` | تحديث التوقعات وإضافة تغطية. |

## Final Git state
- Branch `main`; HEAD `add69fb1ffe0230330ac7a0104240fa56c6df936`; التغييرات محلية غير ملتزَمة.
- لا commit/push/PR/merge/release/deploy.

## Next step
- مراجعة مستقلة (E6) على فرع `agent/*`، ثم CI (E5)، ثم قبول المالك (E7) ورفع حي واحد (E8).

## OHB2-F01-CREATION-WORKER-SQLITE-FAILURE-RECOVERY (2026-12-11) — DONE (محلي، غير منشور)

### Goal
إصلاح F-01: فشل SQLite عابر كان يترك طلب إنشاء شات في `claimed`/`starting` بلا استرجاع داخل التشغيل.

### Acceptance criteria
1. فشل قبل POST ⇒ عودة آمنة إلى `pending` مع retry محدود.
2. فشل بعد POST وقبل حفظ `task_id` ⇒ `unknown` صريح، بلا POST مكرر.
3. فشل عند `complete_creation_done` ⇒ لا `failed` كاذب، مع الحفاظ على `task_id`.
4. استرجاع عند إعادة التشغيل، وعدم كسر lifecycle القائم.
5. لا migration ولا worker جديد ولا تغيير في إعدادات المرفقات.

### Implementation
- `bot/outbox.py`:
  - `CREATION_CLAIM_STALE_SECONDS=30` و`CREATION_STARTING_STALE_SECONDS=300`.
  - `_creation_safe_transition(...)` لـ CAS آمن عند فشل القاعدة.
  - `_reclaim_stale_creation_jobs(...)` يستدعى فقط عند خمول الـ worker: `claimed` ⇒ `pending`، `starting+task_id` ⇒ `pending` (poll فقط)، `starting` بلا `task_id` ⇒ `unknown`.
  - معالجة `sqlite3.Error` عند `claim_creation_starting` و`set_creation_starting` و`complete_creation_done`.
- `tests/test_creation_sqlite_failure_recovery.py` (9 اختبارات): الحقن عند النقاط الثلاث + CAS + restart + stale ownership + عدم سرقة claim حديث.

### Verification (actual)
```text
$ python -m pytest -q tests/test_creation_sqlite_failure_recovery.py
9 passed in 1.33s

$ python -m pytest -q tests/test_creation.py tests/test_wp05_worker_correctness.py tests/test_creation_sqlite_failure_recovery.py
32 passed in 4.28s

$ python -m pytest -q
3423 passed, 60 subtests passed in 319.14s

$ python -m pyflakes bot/ automation/ tools/ main.py tests/
PYFLAKES:0
$ python -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613
BANDIT:0
$ python -m pip_audit -r requirements-dev.txt
No known vulnerabilities found
$ python tools/check_quality_gates.py
quality gates: OK
$ git diff --check
DIFFCHECK:0
```

### Remaining risks / decisions
- `unknown` الناتج عن stale recovery لا يرسل إشعارًا تلقائيًا للمستخدم (الحالة ظاهرة في `/outbox_status creation:<id>`).
- لا سياسة `max attempts` جديدة؛ retry يعتمد على backoff الـ worker + CAS/stale thresholds. لو المالك يريد سقف محاولات صريحًا، فهو قرار منفصل.
- E5 CI وE6 independent review غير متاحين في هذه الجلسة (لا push/PR/مراجع منفصل).
- لا commit/push/PR/merge/deploy.

### Git state
- Branch `main`; HEAD `d2c9972e7e4cd0e3c7364265a2689b0b67947137`.
- تغييرات محلية غير ملتزمة: `bot/outbox.py` + `tests/test_creation_sqlite_failure_recovery.py` + هذا السجل.

## OHB2-F01-FREEBUF-FINDINGS-REMEDIATION (2026-12-18) — PARTIAL (محلي، غير ملتزَم)

### Goal
معالجة ملاحظات المراجعة المستقلة FreeBuf على F-01 مع الحفاظ على ضمانات منع تكرار POST.

### Acceptance criteria
1. عدّاد `attempts` يعكس محاولات إعادة ما قبل POST، ولا توجد إعادة محاولة نهائية بلا سقف معتمد من المالك.
2. إشعار المالك عند تحويل stale runtime إلى `unknown` مع احترام الحذف ومنع التكرار.
3. استرجاع بدء التشغيل يستخدم CAS ولا يطمس حالة أحدث.
4. الطوابع الزمنية التالفة/المفقودة/المستقبلية تُعامَل كـ«غير قابلة لإثبات الحداثة»، والتحوّل
   يُحدَّد **بالحالة** لا بالطابع: `claimed ⇒ pending` (إعادة POST آمنة لأن POST لم يبدأ)،
   `starting + task_id ⇒ pending` (GET فقط)، `starting` بلا `task_id ⇒ unknown` (لا POST
   أبدًا)؛ ولا يصبح أي صف `unknown` مؤهّلًا لـPOST.
5. إكمال ناجح يمسح الخطأ القديم.
6. فحص stale يعمل دوريًا حتى مع وجود طوابير pending مستمرة.
7. نتيجة POST المتأخرة لا تطمس حالة أحدث، مع حفظ `task_id` كدليل.

### Implementation
- `bot/db.py`: `bump_attempts` في `set_creation_status_if_in`، `record_creation_task_id`، CAS اختياري في `set_creation_starting`، ومسح `error` عند `complete_creation_done`.
- `bot/outbox.py`: عدّاد attempts عند فشل ما قبل POST/استرجاع claimed؛ إشعار stale unknown عبر `_after_claim` مع كتم الحذف؛ CAS في `creation_recover`؛ سياسة timestamps تالفة/مستقبلية؛ فحص stale دوري (`CREATION_STALE_SCAN_INTERVAL_SECONDS=30`)؛ CAS بعد POST مع حفظ `task_id`.
- `tests/test_creation_sqlite_failure_recovery.py`: اختبارات انحدار لكل الملاحظات.

### Verification (actual)
- Focused: `pytest -q tests/test_creation_sqlite_failure_recovery.py tests/test_creation.py tests/test_wp05_worker_correctness.py tests/test_outbox_concurrency_28c.py tests/test_resurrection_fix.py tests/test_db.py` → 144 passed in 26.12s.
- Full suite and static checks recorded in the task final report.

### Remaining owner decision
- **اتحلّت**: المالك اعتمد `MAX_CREATION_ATTEMPTS = 10` (بدل المقترح 5) ونُفّذت السياسة كاملة
  في مهمة `OHB2-F01-RETRY-CAP` — التفاصيل في القسم الأخير من الملف.

### Git state
- وقت تنفيذ المهمة (تاريخي): فرع `freebuff/8045f587dfaebfed72f2459c`، أساس
  `c43141845c6dcdc49761bb7b83a0772f584f12c3`، تعديلات غير ملتزَمة. **ده مش الحالة الحالية.**
- الحالة الحالية الموثّقة: فرع `openhands-workspace-6sAeojDtRv3cAZTXiUmmed`، HEAD
  `11686190a2d47ec84e15ebf5af9d1a9bdaa47983` (= `origin/main`)، شجرة نظيفة عند بداية مهمة
  `OHB2-F01-RETRY-CAP`. التفاصيل والتحقق في القسم الأخير من الملف.

## OHB2-F01-RETRY-CAP-IMPLEMENTATION-AND-VERIFICATION (2026-12-18) — DONE (محلي، غير ملتزَم)

### Goal
تنفيذ سياسة إعادة المحاولة المعتمدة من المالك لـF-01: سقف `MAX_CREATION_ATTEMPTS = 10`
على محاولات **ما قبل POST** فقط، تحوّل ذرّي إلى `failed`، إشعار مالك واحد، وأمر استرجاع
يدوي صريح — مع الحفاظ على at-most-once (مفيش POST تاني لأي صف عنده `task_id`).

### القرارات المعتمدة من المالك (منفّذة)
1. `MAX_CREATION_ATTEMPTS = 10` (بدل المقترح 5).
2. العدّاد لمحاولات ما قبل POST فقط، ولصفوف **بلا** `task_id`.
3. استرجاع بدء التشغيل بيعدّ المحاولة (نفس العدّاد).
4. **لا** زيادة عند استئناف الاستطلاع لصف عنده `task_id` (تصحيح NF-09: كان بيعدّ خطأً).
5. تحوّل ذرّي إلى `failed` نهائي عند بلوغ السقف (مفيش `pending` وسيطة).
6. إشعار واحد بعد نجاح CAS، محجوب عند شاهد الحذف، وفشل تيليجرام مايتسرّبش ولا يتكرّر.
7. `/outbox_requeue creation:<id> confirm` للاسترجاع اليدوي (`failed` بلا `task_id` فقط).
8. تحديث الـrunbook وPROGRESS وتصحيح صياغة معيار القبول 4 (NF-06).

### Implementation
- `bot/db.py`: `retry_or_fail_creation_pre_post` — جملة UPDATE واحدة بـ`CASE` + `RETURNING`،
  الأهلية `status='claimed' AND (task_id IS NULL OR task_id='')`؛ `requeue_failed_creation_job`
  (CAS `failed` بلا `task_id` ⇒ `pending`، `attempts=0`، ملاحظة تدقيق)؛ إزالة `bump_attempts`
  الميت من `set_creation_status_if_in`.
- `bot/outbox.py`: `MAX_CREATION_ATTEMPTS=10`، `_creation_exhausted_notice` (فيه `creation:<id>`)،
  `_creation_pre_post_retry`، تقسيم استرجاع stale حسب `task_id`، إشعارات التعافي الموحّدة في
  `_after_claim`، وبدء التشغيل بيعدّ المحاولة ويتحقق من السقف.
- `bot/handlers.py`: `outbox_requeue` (تفويض مالك + `confirm` + رفض كل الحالات غير المسموحة
  وأي صف بـ`task_id`، بلا POST، `wake()` بس) + سطر في `HELP_TEXT`.
- `bot/app.py`: `BOT_COMMANDS` + `CommandHandler("outbox_requeue", ...)`.
- `docs/OPERATIONS_RUNBOOK.md`: السقف ودلالة `attempts`، أهلية ما قبل POST، الاستثناءات،
  حدود الفحص (30s/300s)، `failed` + الإشعار، `/outbox_requeue`، وصف استكشاف عطل.
- `tests/`: T1–T13 + اختبارات وحدة للتحوّل الذرّي وحواجز الاسترجاع + 8 اختبارات للأمر.

### Verification (actual, 2026-12-18)
- Focused: `pytest -q tests/test_creation_sqlite_failure_recovery.py` → **43 passed**.
- Command: `pytest -q tests/test_outbox_commands.py` → **39 passed**.
- Outcome coverage: `pytest -q tests/test_manual_polling_handler_outcome_coverage.py` → **22 passed**.
- Related (9 ملفات: creation/outbox/app/db/resurrection/concurrency) → **247 passed**.
- Full: `python -m pytest -q` → **3466 passed, 60 subtests passed** (exit 0).
- `py_compile` للملفات المعدّلة → exit 0؛ `compileall` للشجرة → exit 0.
- `pyflakes bot/ automation/ tools/ main.py tests/` → exit 0.
- `bandit -r bot/ automation/ tools/ main.py -lll -s B613` → exit 0 (High=0).
- `python3 tools/check_quality_gates.py` → **OK** (G1–G7 PASS، exit 0).
- `git diff --check` → exit 0.
- T12 (تزامن) أُعيد 20 مرة → إشعار واحد وتحوّل واحد في كل مرة.

### Not verified / limitations
- CI (E5) لم يُشغَّل: ممنوع في هذه المهمة. مفيش نداءات Telegram/Agent Server/إنتاج.
- مفيش ادّعاء exactly-once؛ الضمان **at-most-once** فقط.
- تزامن **متعدد المضيفين** على نفس ملف SQLite غير مُختبَر (نفس قيد المراجعة السابقة).
- فشل إشعار الاستنفاد (تيليجرام) بيتسجّل WARNING ومايتكرّرش؛ السجل يفضل `failed` ومرئي
  بـ`/outbox_status` (مش في `/outbox` لأنه بيعرض غير المنتهي فقط).

### Git state (verified at end of task)
- Branch: `openhands-workspace-6sAeojDtRv3cAZTXiUmmed` (بلا upstream؛ `main` ← `origin/main`).
- HEAD: `11686190a2d47ec84e15ebf5af9d1a9bdaa47983` (لم يتغيّر؛ الـcommit المراجَع).
- التعديلات محلية غير ملتزَمة: 9 ملفات (لا commit/push/PR/CI/deploy).

---

# OHB2-AUTO-AGENT-FINAL-RESPONSE-DELIVERY-R1 (2026-12-18)

## الهدف
تسليم **الرد النهائي الفعلي** للـ agent للمالك عبر تيليجرام تلقائيًا عند اكتمال المهمة،
عبر `Notifier`/`inbox`/`outbox` الموجودة — بدون مراجعة مستقلة ولا مزوّد LLM ولا توكن GitHub.

## خط الأساس (قبل التعديل)
- Branch `openhands-workspace-6sAeojDtRv3cAZTXiUmmed` (بلا upstream) · HEAD `11686190…`
- 9 ملفات معدّلة (عمل F-01 retry-cap) + 887/-48 · لا untracked · لا stash.

## نتيجة التدقيق (Phase 1)
- الاكتشاف: `Notifier.tick` يستطلع `execution_status` كل `NOTIFIER_INTERVAL` (25s) ويقارن
  بـ`notification_state`؛ الانتقال النهائي يُسجَّل حدثًا دائمًا في `notification_inbox`.
- الرسالة الحالية عند الاكتمال: `format_notification` + `"\n\nرد الـ agent:\n"` + الرد
  (كان `get_last_reply`). الرد **مش** مخزّن في الـinbox (سقف صغير) — بيتجلب وقت التسليم.
- إعادة الاستخدام عند إعادة التشغيل: `_recover_pending_events` + lease + `notifier_pending`.
- **فجوتان اكتُشفتا:** (1) `finished` بدون رد كان يُبعت كأنه اكتمال عادي بلا تنبيه؛
  (2) `get_last_reply` كان يرجّع أحدث رسالة agent **بلا شرط** إنها بعد آخر برومت ⇒
  احتمال تسليم رد دور سابق/وسيط كرد نهائي.

## التنفيذ (Phase 2)
- `bot/openhands_client.py`: `get_final_reply()` — أحدث MessageEvent(agent) أو FinishAction
  **أحدث زمنيًا من آخر رسالة مستخدم**؛ أي طابع غائب/غير مفهوم أو غياب برومت ⇒ `None`
  (fail closed). نافذة `FINAL_REPLY_WINDOW = 100` (أقصى limit موثّق).
- `bot/notifier.py`: `_compose_message(message, status, reply)` بدل `_append_final_reply`؛
  عند `finished` بلا رد ⇒ تنبيه صريح `⚠️ مفيش رد نهائي متاح…`؛ `_final_reply` يستخدم
  `get_final_reply` ويسجّل `log.info` عند الغياب (بلا محتوى حسّاس).
- بلا تغيير في: ضمانات at-most-once، الـlease، `notifier_pending`، `outbox`، `db`، الـhandlers.

## الاختبارات (Phase 3)
- `tests/test_openhands_client.py` +8: رد صحيح، رد دور سابق مرفوض، FinishAction أحدث،
  تجاهل الأقدم، بلا رسالة مستخدم، بلا طابع، تساوي الطابع، شكل الطلب (kind/limit/sort).
- `tests/test_notifier_final_response.py` +5: إعادة تشغيل بتسليم معلّق (مرة واحدة)،
  إشعارات معطّلة، HTML escaping، عدم تسريب سر في اللوج، رد قديم لا يُسلَّم كنهائي.
- `tests/test_n1002_notifier_disabled_recovery.py`: تحديث توقّع واحد ليضم التنبيه الصريح
  (سلوك مقصود جديد، مش إضعاف فحص).

## التحقق (Phase 4) — نتائج فعلية
- Focused (10 ملفات notifier/client/messages/4b): **289 passed** (exit 0).
- Full suite: **3479 passed, 60 subtests passed** (316.80s، exit 0) — كان 3466 ⇒ +13.
- `py_compile` للملفات المعدّلة → exit 0 · `pyflakes bot/ automation/ tools/ main.py tests/` → exit 0
- `bandit -r bot/ main.py -lll -s B613` → exit 0 · `tools/check_quality_gates.py` → OK (exit 0).

## قيود معروفة
- الرد يُقرأ **وقت التسليم**؛ لو المستخدم بعت رسالة جديدة بعد الاكتمال قبل التسليم،
  الشرط (أحدث من آخر برومت) قد يرفض الرد ⇒ يُقال «غير متاح» صريح (لا رد خاطئ).
- ضمان **at-most-once** لا exactly-once (نافذة غموض تيليجرام الموثّقة قائمة).
- الردود > 3 أجزاء تُرسل كملف `report.md` (مسار `send_long` القائم) — النص كامل ومرتّب.

## Notion (Phase 5) — BLOCKED
- لا يوجد `NOTION_API_KEY` ولا أداة Notion في هذه البيئة (فحص أسماء متغيّرات البيئة فقط،
  بلا طباعة قيم). لم يتم إنشاء/تعديل أي صفحة. المحتوى الجاهز للّصق مرفق في تقرير المهمة.

## حالة Git
- HEAD لم يتغيّر `11686190a2d47ec84e15ebf5af9d1a9bdaa47983`؛ لا commit/push/PR/CI/deploy.
- الملفات المعدّلة الآن 14 = 9 (F-01) + 5 (هذه المهمة): `bot/notifier.py`,
  `bot/openhands_client.py`, `tests/test_notifier_final_response.py`,
  `tests/test_openhands_client.py`, `tests/test_n1002_notifier_disabled_recovery.py`.

---

# OHB2-AUTO-AGENT-REPLY-INVALIDATION-ON-OWNER-INPUT-R2 (2026-12-18)

## الهدف
عرض رد الـ agent يبقى **مؤقتًا**: أول مدخل مالك جديد (برومت/أمر/نص/مرفق) يحذف كل رسائل
العرض السابق فورًا **قبل** أي معالجة، ويمنع تسليم أي جزء قديم بعد كده.

## خط الأساس
- Branch `openhands-workspace-6sAeojDtRv3cAZTXiUmmed` (بلا upstream) · HEAD `11686190…`
- 14 ملفًا معدّلًا (F-01 + R1) · لا untracked · لا stash.

## التدقيق (Phase 1)
- نقطة الدخول الوحيدة لكل تحديثات getUpdates: `TelegramPoller.process_updates` →
  `dispatch_and_wait` (polling.py). مفيش webhook (بيتحذف عند الإقلاع) ومفيش Updater.
- `send_long` كان بيرجّع آخر رسالة فقط، و`_send_report_file` ماكانش بيرجّع الرسالة ⇒
  معرّفات الأجزاء/الملف ماكانتش متاحة.
- حذف تيليجرام القائم: `outbox._safe_delete_message` (not-found = سليم) و`refresh.py`
  (BadRequest/Forbidden). 48 ساعة: `BadRequest` دائم.

## التنفيذ (Phase 2/3)
- `bot/db.py`: جدول `agent_response_display` (chat_id PK، generation، message_ids JSON،
  last_input_update_id، last_delete_error) + `response_generation` / `get_response_display`
  / `response_input_seen` / `begin_response_input` (ذرّي) / `record_response_message`
  (CAS على الجيل، بينشئ الصف أول مرة) / `note_response_delete_error`. إضافي `IF NOT EXISTS`.
- `bot/response_display.py` (جديد): `invalidate_previous_response` (جيل جديد + حذف القديم)،
  `delete_response_messages` (تصنيف already_gone/permanent/transient، محاولة واحدة)،
  `track_response_part` (الجزء القديم بيتشال فورًا)، `classify_delete_error`.
- `bot/sender.py`: `send_long(..., on_part=None)` — كل جزء/ملف بيتنادى عليه بعد الإرسال؛
  `False` ⇒ توقّف فوري. الملف بيرجّع الرسالة عشان يتسجّل معرّفها.
- `bot/polling.py`: `dispatch_and_wait` → `_invalidate_previous_response` **قبل** الطابور،
  معزول الأخطاء (فشل الحذف/القاعدة مايمنعش المعالجة). الرسائل فقط (كولباك مستثنى بقرار موثّق).
- `bot/notifier.py`: `_deliver_display` — عرض `finished` بيتسجّل بجيل الشات، والباقي
  (إشعارات حالة) مش بيتتبّع ⇒ مش بيتحذف.

## الاختبارات (Phase 4)
`tests/test_response_display_invalidation.py` — 19 اختبارًا يغطّي الـ15 سيناريو المطلوبة:
برومت/نص عادي/أمر (قبل المعالجة)/مرفق، أجزاء متعددة، ملف report.md، عدم حذف إشعارات
غير متعلقة، تكرار تحديث، سباق أثناء التسليم، جزء قديم مرفوض، إعادة تشغيل، فشل حذف لا
يعطّل الرسالة، بلا معرّفات، محادثات متعددة، 48 ساعة (محاولة واحدة + تسجيل)، not-found
= نجاح، تصنيف الأخطاء، وفشل القاعدة لا يرفع استثناء.

## التحقق (Phase 5) — نتائج فعلية
- R2: **19 passed** · R1+notifier+polling: **255 passed** · handlers/attachments: **265 passed**
- Full suite: **3498 passed, 60 subtests** (359.63s، exit 0) — كان 3479 ⇒ +19.
- `py_compile` → 0 · `pyflakes` → 0 · `bandit` → 0 · `check_quality_gates` → OK · `git diff --check` → 0.
- تحديث مقصود: عدّاد الجداول 28→29 في `test_def011_a_option_b_limits` و`test_def011_fs_offload`
  + توثيق الجدول في `docs/OPERATIONS_RUNBOOK.md §4` (اختبارات حماية المخطط).

## حدود معروفة
- بعد **48 ساعة** أو بدون صلاحية: الحذف مرفوض نهائيًّا ⇒ يتسجّل `last_delete_error` +
  WARNING، **بلا إعادة محاولة**، ومفيش ادّعاء نجاح.
- كولباك (أزرار) مش «رسالة» ⇒ مايبطّلش العرض (القرار موثّق).
- إعادة تسليم نفس `update_id` أو تحديث أقدم/معالَج مسبقًا ما بتعيدش الإبطال؛ القرار الدائم
  بيستخدم `processed_updates` + `update_failures` + `acknowledgment_boundary` + آخر مدخل
  للشات داخل معاملة ذرّية (اتحدّث في `OHB2-R2-R3-INDEPENDENT-REVIEW-BLOCKERS-REMEDIATION`).
- فشل حذف عابر واحد مايتعاودش (تفاديًا لحلقة لا نهائية) — العرض القديم قد يفضل ظاهرًا.

## Notion (Phase 6) — BLOCKED
- لا `NOTION_API_KEY` ولا أداة Notion (0 متغيّرات). لم تُنشأ/تُعدَّل أي صفحة؛ المحتوى
  الجاهز للّصق في تقرير المهمة.

## حالة Git
- HEAD `11686190a2d47ec84e15ebf5af9d1a9bdaa47983` بلا تغيير؛ لا commit/push/PR/CI/deploy.
- 18 ملفًا معدّلًا + ملفان جديدان (`bot/response_display.py`, `tests/test_response_display_invalidation.py`).

---

# PROGRESS — OHB2-PROMPT-BATCHING-OWNER-MESSAGE-CLEANUP-AND-EPHEMERAL-SUCCESS-R3 (2026-12-18)

## Stage 1 — Intake and requirements contract
| Field | Value |
|---|---|
| Task ID | `OHB2-PROMPT-BATCHING-OWNER-MESSAGE-CLEANUP-AND-EPHEMERAL-SUCCESS-R3` |
| Type | behaviour change (prompt batching + confirmation lifecycle) |
| Baseline | branch `main`, HEAD `bdc2b227bc7425eda647345f8aea0e6664cc3f1d` (= `origin/main`), clean tree |
| In scope | `bot/db.py`, `bot/outbox.py`, `bot/handlers.py`, affected tests |
| Out of scope | push to `main`, PR/merge, deploy, live Telegram/OpenHands calls, dependency changes |

### Acceptance criteria
1. Consecutive owner messages are collected into one prompt batch using a **fixed 2s window
   anchored to the first message**; a later part never extends the deadline. (E3)
2. The batch is submitted once the original 2s window expires (worker maturity from
   `created_at`). (E3)
3. No per-message acknowledgement is sent on the prompt path. (E3)
4. The single success confirmation (`تم الإرسال بنجاح`) is **transient**: sent once after the
   submission is confirmed, then deleted immediately with the id Telegram returned, in one
   attempt with no retry loop and no persisted cleanup stage. (E3)
   *(Corrected 2026-12-19 under `OHB2-R2-R3-INDEPENDENT-REVIEW-BLOCKERS-REMEDIATION`: the
   legacy `اتبعت ✅` text was stale; delivery now always uses the canonical constant.)*
5. If the confirmation id is unavailable or the delete fails, the row is never reported as
   cleanly cleaned up and nothing is retried endlessly. (E3)
6. Owner-input cleanup (R2) keeps working; full suite + pyflakes + quality gates green. (E3+E4+E1)

## Stage 2 — Design and impact map
- `bot/db.py`: `GROUP_WINDOW` 3s → **2s**; grouping predicate and maturity (`claim_outbox`,
  `claim_outbox_by_id`, `_seconds_until_mature`) anchored on `created_at` (first part);
  boundary stays inclusive (`<=`) to preserve NEW-04 behaviour; new
  `CLEANUP_CONFIRMATION_HANDLED_INLINE` sentinel + `confirmation_already_deleted` on
  `begin_outbox_cleanup`; `note_outbox_cleanup_error`.
- `bot/outbox.py`: `_delete_transient_confirmation` (one attempt, classified outcome);
  inline delete in `_complete_outbox` before persisting the plan; durable plan skips stage 2
  for the sentinel; `CLEANUP_*_DELAY_SECONDS` → 0; docstrings corrected.
- `bot/handlers.py`: removed the per-message "saved/queued" ack and its id tracking.
- Tests: harnesses that run the real `Application` now also stub `telegram.Bot.delete_message`
  (previously the inline delete would have hit the real Telegram API with a dummy token);
  ack/3s assertions updated to R3 semantics; new `tests/test_r3_prompt_batch_lifecycle.py`.
- Risk tiers: High (db grouping/maturity + outbox completion), Medium (handlers), Low (tests/docs).

## Stage 3 — Test-first implementation
New `tests/test_r3_prompt_batch_lifecycle.py` (26 tests at this baseline, later extended): fixed 2s window, no deadline
extension, no per-message ack, immediate delete with the returned id, permanent/transient
delete failure recorded once without retry, send failure keeps the completion pending,
durable plan never deletes the confirmation twice, missing id is not reported as clean.
Existing grouping/NEW-04 tests were rewritten to the R3 semantics (not deleted).

## Stage 4 — Verification evidence
| # | Criterion | Class | Command | Result |
|---|---|---|---|---|
| 1 | 2s window from first part | E3 | `pytest tests/test_r3_prompt_batch_lifecycle.py tests/test_grouping.py tests/test_new04_prompt_grouping_debounce.py` | PASS (42 + 9) |
| 2 | Submit after original window | E3 | same | PASS |
| 3 | No per-message ack | E3 | same + `tests/test_handlers.py`, `tests/test_u04_concurrency.py` | PASS |
| 4 | Transient confirmation deleted inline | E3 | `tests/test_r3_prompt_batch_lifecycle.py`, `tests/test_prompt_cleanup.py`, `tests/test_telegram_prompt_cleanup_durable.py` | PASS |
| 5 | Failures honest, no retry loop | E3 | `tests/test_r3_prompt_batch_lifecycle.py` | PASS |
| 6 | Full suite + static + gates | E1+E4 | see below | PASS |

```text
$ python -m pytest -q
3508 passed, 60 subtests passed in 312.17s   (baseline 3498 passed; +10 new tests)

$ python -m pyflakes bot/ automation/ tools/ main.py tests/
PYFLAKES_EXIT:0

$ python -m pytest -q --cov=bot --cov=main --cov-report=term
TOTAL 10212 statements, 1069 missed, 90%   (ratchet baseline 89.12% — non-decreasing)

$ python3 tools/check_quality_gates.py
quality gates: OK  (exit 0)
```

## Stage 5 — Code quality / self-review
- No test was deleted or weakened to get green: ack assertions became "no reply", timing
  assertions moved to the new window, and cleanup assertions now expect the inline delete.
- Found and fixed during self-review: harnesses without a `delete_message` stub reached the
  real Telegram API (observed `InvalidToken` + an outbound socket) — 8 harness files now stub
  it; stale "3s / T+5 / T+10" docstrings corrected; the exact-window boundary was accidentally
  made exclusive and was restored to the previous inclusive behaviour.
- No debug output, no secrets, no dependency changes.

## Stage 6 — Delivery gate
- Status: **DONE (implementation)** at E1/E3/E4.
- E5 CI: `UNVERIFIED` (branch pushed only if authorized; see Git state).
- E6 independent review: `INDEPENDENT_REVIEW_BLOCKED` (no separate reviewer identity).
- E7 owner acceptance: `UNVERIFIED`.
- Residual/known limits: the confirmation text is visible only for the duration of one API
  round-trip; if the process dies between the inline delete and `begin_outbox_cleanup`, the
  completion intent is recovered and a fresh confirmation is sent/deleted (the previous
  message id is not retried). Legacy rows keep the two-stage cleanup path.

## Changed-file manifest
| Path | Change |
|---|---|
| `bot/db.py` | 2s window, `created_at` anchor, handled-inline sentinel, cleanup error note. |
| `bot/outbox.py` | Inline transient-confirmation delete, zero cleanup delays, sentinel-aware plan. |
| `bot/handlers.py` | Per-message acknowledgement removed. |
| `tests/test_r3_prompt_batch_lifecycle.py` | New R3 acceptance tests (26 at this baseline, later extended). |
| `tests/test_grouping.py`, `tests/test_new04_prompt_grouping_debounce.py` | Rewritten to fixed 2s first-anchored semantics. |
| 8 harness test files | `telegram.Bot.delete_message` stub (no network). |
| 11 other test files | Ack/notice assertions updated to the R3 contract. |

## Git state
- No commit/push/PR in this task unless explicitly authorized by the owner.

---

# PROGRESS — OHB2-R3-OWNER-INPUT-CLEANUP-AND-EXACT-EPHEMERAL-CONFIRMATION-REMEDIATION (2026-12-18)

## Stage 1 — Intake and requirements contract
| Field | Value |
|---|---|
| Task ID | `OHB2-R3-OWNER-INPUT-CLEANUP-AND-EXACT-EPHEMERAL-CONFIRMATION-REMEDIATION` |
| Type | fix (R3 acceptance gaps) — no new feature |
| Baseline | branch `agent/ohb2-r3-prompt-lifecycle`, HEAD `792ad87d9844a0f729e5d540806b460ab147623f`; `main` = `origin/main` = `bdc2b227bc7425eda647345f8aea0e6664cc3f1d`; tree clean at start |
| Objective | Close the two confirmed R3 acceptance gaps: (1) owner input must be deleted only after a confirmed OpenHands submission, independent of anything else; (2) the transient success confirmation must be exactly `تم الإرسال بنجاح`. Preserve F-01/R1/R2. |
| Out of scope | Notion publication (no credentials — BLOCKED), PR/merge/deploy, CI triggers, production Telegram/OpenHands calls, dependency changes |

### Acceptance criteria (this task)
| # | Criterion | Evidence |
|---|---|---|
| 1 | The success confirmation text is exactly `تم الإرسال بنجاح` (constant + emitted message). | E0 + E3 |
| 2 | Owner messages are deleted only after confirmed acceptance, and deletion is not blocked by a failed confirmation notice. | E3 |
| 3 | Failed/uncertain/queued batches are never deleted; deletion failures never resubmit; recovery/duplicate updates never resubmit or double-delete. | E3 |
| 4 | No crossover: confirmation id never enters `telegram_message_ids`/`ack_message_ids`; R2 response-display ids untouched. | E3 |
| 5 | Test harnesses cannot reach external hosts (Telegram/OpenHands) — enforced, not assumed. | E1 + E3 |
| 6 | Full suite, pyflakes, compileall, bandit, coverage ratchet, quality gates, `git diff --check` pass. | E1 + E3 + E4 |

## Stage 2 — Design and impact map
- `bot/outbox.py`: notice constant; `_complete_outbox` now persists + schedules the owner-message cleanup plan **regardless of notice delivery** (the row is already `sent` ⇒ acceptance is authoritative). Order: notice → inline confirmation delete → persist plan → (only if notice delivered) clear completion intent → schedule.
- `bot/handlers.py`: docstring/comment text updated to the exact contract text.
- `tests/conftest.py`: autouse guard that fails any `socket.connect`/`connect_ex` to a non-loopback host (loopback allowed for the local HTTP-server test).
- Rejected: lease/claim on `cleanup_next_at` — it coupled the claim to the wall clock and broke deterministic fake-sleep retries; in-process single-flight is already guaranteed by `_cleanup_keys` (key = outbox id). Cross-process duplicate runners are not a supported deployment (single bot process owns the DB).

## Stage 3 — Tests
`tests/test_r3_prompt_batch_lifecycle.py` rewritten to 26 tests covering the 22 acceptance checks: window (fixed 2s, no extension, next batch), deletion on success / not on failure / not on uncertain / not while queued, delete-failure without resubmit (bounded to `MAX_CLEANUP_ATTEMPTS` then `failed`), restart recovery, duplicate `update_id`, locally handled command, attachment caption, exact text, one confirmation per batch, no progress messages, inline delete with returned id, permanent/transient delete failure recorded once, missing id not claimed clean, notice-failure still cleans owner messages, durable plan idempotence, single-flight scheduling, concurrent workers submit once, no crossover with R2 ids.

## Stage 4 — Verification evidence
| # | Class | What ran | Result |
|---|---|---|---|
| 1 | E0 | `grep`/read of `_OUTBOX_SENT_NOTICE`, `_complete_outbox`, `_run_persisted_cleanup` | text + flow confirmed |
| 2 | E3 | `pytest tests/test_r3_prompt_batch_lifecycle.py` | 26 passed |
| 3 | E3 | focused suites (outbox/handlers/prompt cleanup/durable/grouping/R2/notifier/F01/audit/stabilization) | all pass |
| 4 | E4 | `pytest -q` (full) | 3525 passed, 60 subtests |
| 5 | E1 | pyflakes, compileall, bandit, `check_quality_gates.py`, `git diff --check` | all exit 0 |
| 6 | E4 | `pytest --cov=bot --cov=main` | 90% total (≥ 89.12% baseline) |
| 7 | — | Notion publication | **BLOCKED** — no Notion credential/MCP available |
| 8 | — | CI (E5), independent review (E6), owner acceptance (E7), publication (E8) | **NOT RUN** — not authorized by this task |

## Status
DONE for the code/tests/gates portion of the task; Notion publication BLOCKED (no credentials).

---

# PROGRESS — OHB2-R2-R3-INDEPENDENT-REVIEW-BLOCKERS-REMEDIATION (2026-12-19)

## Stage 1 — Intake and requirements contract

| Field | Value |
|---|---|
| Task ID | `OHB2-R2-R3-INDEPENDENT-REVIEW-BLOCKERS-REMEDIATION` |
| Type | remediation of four blocking review findings |
| Baseline | `review/repo` at `cae1c7a9c1470732b9b72ee32925de2d2df96d65` (tree `d27fb42d1f29b4a219f710800cfb0367d5bd6766`), branch `agent/ohb2-r2-r3-review-blockers-remediation`; clean tree |
| Reviewed candidate | `cae1c7a9c1470732b9b72ee32925de2d2df96d65` (origin/main unchanged) |
| In scope | R2-01, R3-01, R3-02, R3-03, R3 tests/docs |
| Out of scope | F-01/R1 behavior changes, commit/push/PR/merge/CI/deploy, Notion publication unless requested |

### Acceptance criteria

| # | Criterion | Evidence |
|---|---|---|
| 1 | A stale or already-processed Telegram update never starts a new generation or deletes a newer response; decision is durable and atomic; reset semantics are handled and documented. | E0 + E3 |
| 2 | Every R3 completion confirmation uses exactly `تم الإرسال بنجاح`, ignoring legacy persisted `notice_text`; legacy row upgrade test passes. | E0 + E3 |
| 3 | Failed/missing confirmation deletion is never reported as deleted: cleanup ends `failed`, preserves classification, still deletes owner messages where possible, and never resubmits the prompt. Real persisted cleanup runner tests cover Forbidden, transient, already-gone, missing ID with/without owner IDs, and restart. | E0 + E3 |
| 4 | Inline completion and CompletionWorker share one atomic claim/lease; concurrent attempts cannot both send; duplicate worker wakeups and lease-expiry restart recovery are tested; crash window is documented as not exactly-once. | E0 + E3 |
| 5 | Stale R3 statements in PROGRESS and R3/explicit-reply/single-process limits in the runbook are corrected. | E0 |
| 6 | Focused R2/R3/R1/F-01/outbox/handler tests, full suite on an executable temp directory, compileall, pyflakes, Bandit, quality gates and `git diff --check` pass (or report exact limits). | E1 + E3 + E4 |

## Stage 2 — Design and impact map

- **R2-01:** `Database.begin_response_input` now performs an atomic `BEGIN IMMEDIATE` check of `processed_updates`, `update_failures`, `acknowledgment_boundary`, and per-chat `last_input_update_id` before incrementing generation. Older, already-processed, already-attempted, acknowledged or duplicate inputs return `None`; concurrent callers serialize on the DB lock. A lower ID is treated as a new Telegram lifecycle only after a documented ≥7-day idle gap (random update-id reset); token rotation needs an operational polling-state reset (runbook). `response_display.invalidate_previous_response` uses this one decision instead of a separate equality read.
- **R3-01:** `_complete_outbox` always sends `_OUTBOX_SENT_NOTICE`; persisted `completion_pending.notice_text` is ignored for R3 confirmations (no destructive migration; historical rows preserved). Existing stale assertions were updated and a legacy-row upgrade test was added.
- **R3-02:** `_complete_outbox` sets `confirmation_already_deleted` only for confirmed deleted/already-gone/no-confirmation-sent. Failed/missing deletion persists `cleanup_last_error=confirmation_delete=<permanent|transient|missing_id>` via `begin_outbox_cleanup(confirmation_delete_error=...)`. Cleanup runner deletes owner messages but terminal state is `failed`; DB guards prevent `mark_outbox_cleanup_done` from clearing confirmation failure markers and preserve the marker through retries/failure transitions. No prompt resubmit; inline failure is not retried.
- **R3-03:** Added `claim_completion_by_id` and `release_completion_claim`; both use the existing `next_attempt_at` lease/CAS rule. `_complete_outbox` claims unless `claimed=True` (only `CompletionWorker` after its `claim_completion_due`), so inline `_post_claimed` cannot bypass ownership. Failed sends release only the matching lease so worker retry/backoff works immediately; lease expiry recovers after crash. Crash window after Telegram accepts a message but before local clear remains documented (no exactly-once claim).
- **Docs/tests:** Updated `docs/OPERATIONS_RUNBOOK.md` R3 section, R2 stale-gate note, explicit-reply exemption (intentional NEW-02 behavior, not changed), single-process assumption, and troubleshooting; corrected stale R3 text/test count in this file. New tests live in `tests/test_response_display_invalidation.py` and `tests/test_r3_prompt_batch_lifecycle.py`; stale old-text assertions updated in `tests/test_stabilization_f02_f06.py` and `tests/test_audit_remediation_f01_f07.py`.

## Stage 3 — Test-first implementation

- R2 new tests: older 12→11 rejected; processed update redelivered while ack stalled; processed update above last input rejected by durable boundary; duplicate after restart; genuine new update invalidates after stale rejection; concurrent older/newer and concurrent new updates around invalidation boundary.
- R3 new tests: legacy `اتبعت ✅` pending row sends exact canonical text after upgrade; real persisted cleanup runner for Forbidden, transient, already-gone, missing ID with owner IDs, missing ID with zero owner IDs, owner-deletion Forbidden exhaustion, restart preservation; atomic lease tests with sender held in flight from inline vs worker and worker vs inline, duplicate worker wakeups, lease-restart recovery and no stranded row.

## Stage 4 — Verification evidence

| # | Class | Command | Result |
|---|---|---|---|
| 1 | E3 | `TMPDIR=/dev/shm ../venv/bin/python -m pytest -q tests/test_response_display_invalidation.py tests/test_r3_prompt_batch_lifecycle.py` | `65 passed in 2.49s` (27 R2 incl. reset; 38 R3 incl. 12 new R3 tests). Also earlier default `/tmp` run (before final reset test): R2 `26 passed in 39.62s`, R3 `38 passed in 60.68s`. |
| 2 | E3 | `TMPDIR=/dev/shm ../venv/bin/python -m pytest -q tests/test_audit_remediation_f01_f07.py tests/test_r3_prompt_batch_lifecycle.py tests/test_response_display_invalidation.py tests/test_outbox.py tests/test_outbox_commands.py tests/test_outbox_concurrency_28c.py tests/test_outbox_pre_cas_recovery.py tests/test_outbox_tombstone_toctou.py tests/test_outbox_notice_tombstone.py tests/test_handlers.py tests/test_f01_l2_legacy_null_recovery.py tests/test_f01_operator_recovery.py tests/test_f01_deliver_outbox_constrained_claim.py tests/test_f01_reaper_fs_offload.py` | `460 passed in 8.66s` |
| 3 | E3 | `TMPDIR=/dev/shm ../venv/bin/python -m pytest -q tests/test_manual_polling_outcome_and_ack.py tests/test_manual_polling_handler_outcome_coverage.py tests/test_stage2_custom_polling.py tests/test_stage2_high_ack_blocking_fix.py tests/test_stage4_f1_status_operational_ack.py tests/test_wp07_atomic_state_outcome.py tests/test_new01_cancel_prompt_atomicity.py tests/test_new02_prompt_grouping_identity.py tests/test_new04_prompt_grouping_debounce.py tests/test_grouping.py tests/test_automatic_prompt_routing.py` | `210 passed in 6.84s` |
| 4 | E3 | `TMPDIR=/dev/shm ../venv/bin/python -m pytest -q tests/test_prompt_cleanup.py tests/test_telegram_prompt_cleanup_durable.py tests/test_resurrection_fix.py tests/test_conversation_deletion.py tests/test_stabilization_f02_f06.py tests/test_audit_remediation_f01_f07.py` | `128 passed in 2.18s` |
| 5 | E3 | `TMPDIR=/dev/shm ../venv/bin/python -m pytest -q tests/test_def011_a_option_b_limits.py tests/test_def011_fs_offload.py tests/test_def011_review_remediation.py` | `67 passed in 2.15s` |
| 6 | E1 | `compileall`; `pyflakes`; `bandit -r bot/ automation/ tools/ main.py -lll -s B613 -q`; `tools/check_quality_gates.py`; `git diff --check` | all exit 0 |
| 7 | E4 | `unshare -rm sh -c 'mount -t tmpfs -o size=3G,exec tmpfs /tmp/ohb-fast && TMPDIR=/tmp/ohb-fast ../venv/bin/python -m pytest -q'` | **PASS** — `3544 passed, 1 skipped, 60 subtests passed in 128.50s`, exit 0; one complete full-suite invocation in an executable temporary directory (`exec` tmpfs, not the noexec `/dev/shm`). A prior `/tmp` attempt was cut at 83% by a runner restart; a separate `/dev/shm` run had only noexec/disk-full environment failures (7 `test_start_script` permission errors; 16 SQLite `database or disk is full`). |

## Stage 5 — Code quality / self-review

- No F-01/R1 behavior changed. `git diff --check` confirms whitespace. Self-review only; not independent review or owner acceptance.
- Extra self-review fix: reset-gap logic originally compared `agent_response_display.updated_at`, but response tracking refreshes that field. Added additive `last_input_at` column (with migration fallback to `updated_at`) so the seven-day Telegram random-reset rule uses the last input time; reset test passes.
- `/dev/shm` full-run failures were inspected: only noexec/disk-full environment failures; no code/test assertion failures outside those.

## Stage 6 — Delivery gate

- Status: `DONE` for implementation, tests, docs and local verification at E0/E1/E3/E4. One complete full-suite invocation exited 0: `3544 passed, 1 skipped, 60 subtests passed in 128.50s` with an executable temporary directory.
- E5 CI: not run (prohibited). E6 independent review: not performed here (fresh reviewer required). E7 owner acceptance: not obtained. Notion: not updated by this task (no publication request).
- Remaining risks: Telegram has no idempotency key for message sends; a crash after Telegram accepts the transient confirmation but before the local completion row is cleared can resend the confirmation after lease expiry. Deletion after 48h/without rights stays rejected and is reported honestly. Resume of old lower `update_id` after long idle gap is handled; bot-token rotation/reinitialization still needs explicit operational polling-state reset (documented in runbook) because old IDs can collide.

---

# PROGRESS — OHB2-R2-F01-SEVEN-DAY-UPDATE-ID-RESET-END-TO-END-REMEDIATION (2026-12-19)

## Stage 1 — Intake and requirements contract

| Field | Value |
|---|---|
| Task ID | `OHB2-R2-F01-SEVEN-DAY-UPDATE-ID-RESET-END-TO-END-REMEDIATION` |
| Type | fix independently confirmed High finding (R2-F01) |
| Baseline | `de4deb1d321c68e1dd8f0a74f85e92b499b55d2b` (parent `cae1c7a9c1470732b9b72ee32925de2d2df96d65`), branch `openhands-workspace-2nKZjlEqCl9ZgmRiJod9Ty`, clean before edits |
| In scope | automatic seven-day lower-`update_id` reset lifecycle, polling bootstrap/loop, dedupe blocklist, token-rotation reset path, regression tests/docs |
| Out of scope | commit/push/PR/merge/CI/deploy, unrelated refactors, R3 behavior changes |

### Acceptance criteria

| # | Criterion | Evidence |
|---|---|---|
| 1 | A lower `update_id` is fetched, accepted, processed, and acknowledged after ≥7 days of inactivity with a real acknowledgement boundary. | E3 `test_seven_day_lower_update_id_is_fetched_accepted_and_acknowledged` |
| 2 | The reset is atomic, restart-stable, and does not reprocess old processed/failed updates. | E3 reset/restart/blocklist tests |
| 3 | Missing/malformed activity evidence fails safe (no automatic reset); token rotation uses the same mechanism with an exact tested procedure. | E3 missing/malformed/tool tests |
| 4 | A reset cannot race with active processing or let an old batch commit into the new lifecycle; interrupted reset rolls back and recovers after restart. | E3 concurrency/interrupted tests |
| 5 | Existing polling, acknowledgement, R2/R3/F-01 behavior is preserved. | E3 focused 323 passed; E4 full 3562 passed |
| 6 | Docs/runbook updated; compileall, pyflakes, Bandit, quality gates, `git diff --check` pass. | E1 results below |
| 7 | Notion task page updated. | **BLOCKED** — no `NOTION*` env, tool, or MCP in this environment |

## Stage 2 — Reproduction and root cause

- **Baseline reproduction (before fix):** `tests/test_f01_seven_day_update_id_reset.py::test_seven_day_lower_update_id_is_fetched_accepted_and_acknowledged` **FAILED** at `assert [u.update_id for u in fetched] == [5]`: bootstrap resumed from `boundary+1 = 13`, so Telegram never returned the lower pending update; `begin_response_input(5)` also returned `None`.
- **Root cause:** the reset rule was applied only *inside* `begin_response_input` (display invalidation). Polling still started from `boundary+1`, so the lower update was filtered out before it could reach that check. The decision was also tied to display `updated_at` and had no lifecycle boundary.
- **Fix policy:** one durable `polling_lifecycle`. The poller checks `polling_last_activity_at` at bootstrap and before every fetch; if a current-lifecycle boundary exists and the idle gap is ≥7 days, it atomically increments the lifecycle and clears the boundary. The next fetch uses `offset=None`, so the lower update is delivered. Old `processed_updates` / `update_failures` / `update_resolutions` rows remain a seen-blocklist by default, so old redeliveries are rejected, not reprocessed. Missing/malformed activity evidence means no automatic reset (fail-safe).

## Stage 3 — Implementation and tests

- `bot/db.py`: added `polling_lifecycle`, `polling_lifecycle_started_at`, `polling_lifecycle_previous_boundary`, `polling_last_activity_at`; `lifecycle` columns on `processed_updates`, `update_failures`, `update_resolutions`, `agent_response_display`; lifecycle-aware `begin_response_input`, `commit_batch_outcomes`, `record_response_message`, `mark_update_outcome`, `record_update_failure`, operator/legacy recovery, status queries and pruning; atomic `maybe_reset_polling_lifecycle` / `reset_polling_lifecycle`; previous-lifecycle blocklist helpers.
- `bot/polling.py`: reset check in `bootstrap` and before each `fetch`; captures the lifecycle before dispatch and passes it to `commit_batch_outcomes`, so an in-flight old batch cannot commit after a reset.
- `bot/handlers.py`: dedupe guard also stops update IDs seen only in a previous lifecycle (failed/processed/resolution), logging instead of silently processing them.
- `tools/reset_polling_lifecycle.py`: exact owner procedure for token rotation; `--clear-seen` only for a real token change.
- `docs/OPERATIONS_RUNBOOK.md`: automatic reset, fail-safe fallback, token-rotation procedure, old-ID blocklist and `--clear-seen` warning.
- `tests/test_f01_seven_day_update_id_reset.py`: 17 end-to-end tests driving real `TelegramPoller` bootstrap/loop/process and real `Database`; fake transport only. Covers fetch/accept/ack, restart stability, pre-7-day rejection, duplicates, stale redelivery, normal update, missing/malformed activity, old-batch race, active-input race, interrupted reset + restart, token rotation default and `--clear-seen`, previous-lifecycle failure/processed collisions, and loop-before-fetch reset.

## Stage 4 — Verification evidence

| # | Class | Command | Result |
|---|---|---|---|
| 1 | E3 | `TMPDIR=/tmp/review-tmp /tmp/review-venv/bin/python -m pytest -q tests/test_f01_seven_day_update_id_reset.py` | `17 passed in 2.52s`, exit 0 |
| 2 | E3 | `TMPDIR=/tmp/review-tmp ... pytest -q` focused set (F-01 reset, R2 invalidation, R3 lifecycle, manual polling/ack, custom polling, high-ack, status/ack, operator recovery, legacy-null recovery) | `323 passed in 29.98s`, exit 0 |
| 3 | E4 | `TMPDIR=/tmp/f01-full-tmp /tmp/review-venv/bin/python -m pytest -q` (one complete invocation) | `3562 passed, 60 subtests passed in 282.80s (0:04:42)`, `wait` exit 0 |
| 4 | E1 | `compileall` | exit 0 |
| 5 | E1 | `pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| 6 | E1 | `bandit -r bot/ automation/ tools/ main.py -lll -s B613 -q` | exit 0 |
| 7 | E1 | `python tools/check_quality_gates.py` | `quality gates: OK`, exit 0 |
| 8 | E1 | `git diff --check` | exit 0 |
| 9 | E0 | `git status --porcelain`, `git diff --stat` | 4 modified + 2 new code/docs files; code/docs diff SHA-256 `2dc28353979e2b025fb791b785ba1966ce4a7004ae159e8592b58afae70d41ce` (before this PROGRESS entry) |

## Stage 5 — Code quality / self-review

- Scope stayed on the reset lifecycle and regression tests; no unrelated refactors, dependency changes, or R3 behavior changes.
- Response display writes use `BEGIN IMMEDIATE` and re-check lifecycle inside the transaction, so a response part cannot overwrite a concurrent reset.
- Self-review only. This is not independent review (E6), CI (E5), or owner acceptance (E7).

## Stage 6 — Delivery gate

- **Status: `PARTIAL`** — implementation, tests, docs, and local verification are complete; the Notion task-page update is **BLOCKED** (no `NOTION*` environment variable, tool, or MCP in this runtime).
- **Not verified / not run:** Notion update (BLOCKED); CI (not run — no commit/push); independent review (not performed — same implementation identity); owner acceptance (not granted); production Telegram/OpenHands calls.
- **Residual risk:** token rotation with `--clear-seen` deletes old dedupe rows by design; use it only when the token actually changed. Same-token reinitialization must not use `--clear-seen`.
- **Branch/commits:** no commit, no push. Working tree: `bot/db.py`, `bot/handlers.py`, `bot/polling.py`, `docs/OPERATIONS_RUNBOOK.md` modified; `tests/test_f01_seven_day_update_id_reset.py`, `tools/reset_polling_lifecycle.py` new.
- **Next step:** owner supplies Notion credentials/tool (or accepts a prepared entry) and an independent reviewer verifies the snapshot.

---

# PROGRESS — OHB2-F01-LIFECYCLE-ACKNOWLEDGEMENT-AND-DEDUPLICATION-FAIL-REMEDIATION (2026-12-19)

## Goal
Remediate the fresh independent review findings: lifecycle-scoped update dedupe, previous-lifecycle
classification (resolved/unresolved, never `duplicate_completed`), unresolved-collision fail-closed
boundary, response-display lifecycle scoping, durable processing claims, poller owner lease,
token-change verification for destructive `clear-seen`, and docs/tests.

## Acceptance criteria
1. Old/redelivered previous-lifecycle ids never become `duplicate_completed`, never advance the
   current boundary, and never delete a newer response; unresolved old ids block acknowledgement.
2. Current failures remain retryable; a current durable success is final; claims do not imply ack.
3. A previous legacy NULL/failure can be resolved only with an operator resolution scoped to its
   own lifecycle; evidence remains visible.
4. Two live pollers cannot both poll (durable lease), and two workers cannot execute the same
   `(update_id, lifecycle)` concurrently (durable claim with TTL/CAS release).
5. `clear_seen` is impossible without explicit confirmation plus a verified SHA-256 token change;
   same-token/missing evidence deletes nothing.
6. Full suite, compileall, pyflakes, Bandit, pip-audit and quality gates pass.

## Implementation summary
- `bot/db.py`: lifecycle columns/rebuild migration for `processed_updates`, `update_failures`,
  `update_resolutions`; lifecycle-aware outcomes/boundary/pruning; previous-lifecycle classifier;
  unresolved collision diagnostic; response display lifecycle; token fingerprints; owner lease;
  per-update claims; audited resets.
- `bot/polling.py`: lease acquisition/heartbeat/release; previous-lifecycle/final/claim-busy dispatch
  protection; batch lifecycle guard; claim release on retryable outcomes.
- `bot/handlers.py`: previous-lifecycle dedupe guard; diagnostics in `/updates_status`.
- `bot/update_outcomes.py`: previous lifecycle categories are explicitly ineligible.
- `bot/app.py`: records first token fingerprint (never overwrites a different one).
- `tools/reset_polling_lifecycle.py`: `--clear-seen` requires `--confirm-token-change` + verified
  SHA-256 token difference; non-destructive default.
- `docs/OPERATIONS_RUNBOOK.md`: 33-table inventory, lease/claim, token reset procedure.
- Tests: new `tests/test_f01_seven_day_update_id_reset.py` and
  `tests/test_f01_lifecycle_concurrency.py`; updated schema counts and one obsolete dispatch
  expectation for already-durable outcomes.

## Verification evidence
- `python -m pytest -q --timeout=60` → `3573 passed, 60 subtests passed` (single full invocation).
- `python -m compileall -q bot automation tools tests main.py` → 0.
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` → 0.
- `python -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613` → 0.
- `python -m pip_audit -r requirements-dev.txt` → no known vulnerabilities.
- `python3 tools/check_quality_gates.py` → `quality gates: OK` (G1–G7 PASS).
- `git diff --check` → 0.

## Not verified / residual
- E5 CI: not run (not authorized in this session).
- E6 independent review: this work is implementation; a separate reviewer is still required.
- No live Telegram E2E; no claim of exactly-once Telegram delivery. A crash after Telegram accepts a
  message but before the local outcome/claim commit can still duplicate delivery on recovery.
- `clear_seen` is destructive by design and must only be run after a real token change with the bot
  stopped; it is gated by fingerprints, not by a Telegram API call.

## Git state
- Branch: `openhands-workspace-2nKZjlEqCl9ZgmRiJod9Ty`; changes uncommitted (implementation workspace).

---

# PROGRESS — OHB2-SINGLE-ACTIVE-BOT-CONTROL-MESSAGE-IMPLEMENTATION (2026-12-19)

## Stage 1 — Task intake and requirements contract

| Field | Value |
|---|---|
| Task ID | `OHB2-SINGLE-ACTIVE-BOT-CONTROL-MESSAGE-IMPLEMENTATION` |
| Type | feature + lifecycle/concurrency |
| Objective | At most one active `/start` or `/chat` inline-keyboard control message per chat. |
| In scope | `/start`, `/chat` successful conversation view, shared lifecycle, SQLite settings state, tests, runbook, deferred review record. |
| Out of scope | Callback navigation redesign, retired Mini App, unrelated bot/user messages, production Telegram calls, commit/push/PR/deploy, independent review execution. |

### Baseline Git state
- Repo: `/workspace/project/OpenHandBot`; branch: `main`; HEAD: `12e23a25690a40402c71212ad50f5334ff9f32cb`.
- Tree: `5e1da1073323814b6015dfa797142660d3012afa`; working tree clean before edits.
- No pre-existing modified/untracked files were discarded.

### Acceptance criteria
1. `/start` replaces any stored active control message by deleting it before the new inline-keyboard message is sent and persisted.
2. `/chat` successful conversation view applies the same delete-before-send/persist-after-send lifecycle.
3. Repeated and alternating commands leave at most one live control message and one stored active ID.
4. Already-gone stale IDs are cleared safely; delete permission/transient failures abort the replacement and retain a durable diagnostic; send failures do not persist; persistence failures do not claim success and attempt rollback.
5. Competing operations for the same chat are serialized; restart restores the stored ID; unrelated messages and existing inline callbacks are untouched.
6. Focused tests, relevant tests, full suite, compileall, pyflakes, Bandit and quality gates are recorded honestly.

## Stage 2 — Design and impact map
- Chosen approach: a shared `bot/control_message.py` lifecycle with one `asyncio.Lock` per chat, invoked by `/start` and the `/chat` command path. State lives in the existing `settings` table under `active_control_message:<chat_id>`; diagnostics use `control_message_diagnostic:<chat_id>`. No schema migration or parallel store.
- Ordering: read previous → delete previous (classify not-found/permission/error) → clear old state → send → persist new ID. Persistence failure attempts deletion of the just-sent message.
- Safe policies: permission/unknown delete failure aborts before send and keeps the old state; send failure leaves no stored replacement; already-gone ID is reconciled and the new message proceeds; `/chat` with no target or a rejection display does not create a replacement control message (old active, if any, remains).
- Concurrency: process-local per-chat lock; the bot is a single process. Multi-process writers are outside this task.
- Impact: `bot/control_message.py` (new), `bot/db.py` (settings-backed state/diagnostics), `bot/handlers.py` (`/start`, `/chat` command path), `tests/test_handlers.py` (fake message/bot support), `tests/test_single_active_control_message.py` (new), `docs/OPERATIONS_RUNBOOK.md`.

## Stage 3 — Test-first implementation
Added `tests/test_single_active_control_message.py` covering no-previous start/chat, all four replacement combinations, repeated commands, delete-before-send ordering, already-gone IDs, permission failure, send failure, persistence failure, concurrent start/chat, restart, unrelated messages, inline callbacks, and corrupt state.

## Stage 4 — Verification evidence
| # | Class | What ran | Result |
|---|---|---|---|
| 1 | E3 | `python3 -m pytest -q tests/test_single_active_control_message.py` | 20 passed |
| 2 | E3 | relevant handler suite (chat, start atomicity, handlers, 4B, refresh, routing, manual outcome, notifications) | 340 passed |
| 3 | E1 | `python3 -m pyflakes bot/control_message.py bot/db.py bot/handlers.py tests/test_handlers.py tests/test_single_active_control_message.py` | exit 0 |
| 4 | E1 | `python3 -m py_compile bot/control_message.py bot/db.py bot/handlers.py` | exit 0 |
| 5 | E4 | `python3 -m pytest -q --timeout=60` (one complete invocation) | `3593 passed, 60 subtests passed in 352.54s`, exit 0 |
| 6 | E1 | compileall / pyflakes / Bandit / quality gates / `git diff --check` | all exit 0 |

## Stage 5 — Code quality / self-review
- Shared lifecycle is centralized; handlers only supply the send callback.
- No secrets, no new external service, no Mini App change, no unrelated message deletion.
- Known residual: process-local lock only; crash after Telegram accepts the replacement but before the settings commit leaves an untracked message; no Telegram exactly-once claim.
- `/chat` no-history/rejection paths intentionally leave any existing active message untouched.
- `/chat` long-content fallback (text chunks/report.md without an inline keyboard) is content, not a control message; it is not stored as active.

## Stage 6 — Delivery gate
- Status: `IMPLEMENTATION_DONE_REVIEW_DEFERRED` — focused/full tests and static checks passed; independent review not started.
- Deferred review record: `/workspace/artifacts/independent-review-packages/OHB2-SINGLE-ACTIVE-BOT-CONTROL-MESSAGE-DEFERRED-REVIEW-20261219T131858Z/DEFERRED-REVIEW.md`
- Independent review: **NOT STARTED** (deferred).
- Notion: unavailable in this runtime unless credentials/tool appear; do not claim update.

---

# PROGRESS — OHB2-SINGLE-ACTIVE-CONTROL-MESSAGE-REVIEW-FINDINGS-REMEDIATION (2026-12-19)

## Stage 1 — Task intake and requirements contract

| Field | Value |
|---|---|
| Task ID | `OHB2-SINGLE-ACTIVE-CONTROL-MESSAGE-REVIEW-FINDINGS-REMEDIATION` |
| Type | review-findings remediation (L1–L6) + tests + docs |
| Objective | Close or explicitly disposition the six Low findings from the independent PASS review. |
| In scope | `bot/control_message.py`, `bot/db.py`, `bot/handlers.py`, `bot/runtime_lock.py`, `main.py`, focused tests, runbook, progress record. |
| Out of scope | Commit/push/PR/deploy/CI trigger, production Telegram/OpenHands calls, Mini App, unrelated features. |

### Baseline Git state
- Repo: `/workspace/project/OpenHandBot`; branch: `main`; HEAD: `12e23a25690a40402c71212ad50f5334ff9f32cb`; parent: `de4deb1d321c68e1dd8f0a74f85e92b499b55d2b`.
- Reviewed candidate reconstructed in a temporary index: tree `074187da66206ca82594773741e15e81b6818df7`; patch SHA-256 `aba9a9b2e36451d0ca9bcf0220e3af61fddc740ff912a65c8315a4b4f6bafafe` (matches the independent review).
- Working tree before this task: 5 modified + 2 untracked candidate files; preserved.

### Acceptance criteria
1. L1 crash-window mitigation is observable and fail-closed, with deterministic tests and a documented recovery path.
2. L2 has an evidence-based single-writer decision and an enforced runtime safeguard.
3. L3 locks are bounded and removed only when no holder/waiter remains, with concurrency/cancellation tests.
4. L4 delete errors use type-first classification with regression tests for absence, permission, age/restriction, transient, rejected and unknown.
5. L5 long-content fallback sends and persists a usable replacement control keyboard, or fails closed with a diagnostic.
6. L6 adds regression tests for the eight missing scenarios.
7. Focused, relevant, and full tests plus static/quality gates have actual recorded results.
8. Runbook is updated; Notion update is attempted honestly.

## Stage 2 — Design and impact map
- L1: new settings marker `control_message_replacement:<chat_id>`, written before delete/send; a surviving marker blocks automatic replacement with `uncertain_replacement`; no unknown message deletion; manual recovery documented.
- L2: `start.sh`/`main.py` already define one process; `bot/runtime_lock.py` adds a non-blocking OS `flock` on `DB_PATH.writer.lock`, held for the process lifetime.
- L3: per-chat lock registry changed to ref-counted entries removed after the last holder/waiter leaves and the lock is unlocked.
- L4: `BadRequest`/`Forbidden`/`NetworkError`/`RetryAfter`/other `TelegramError`/unknown are classified before narrow message markers.
- L5: `/chat` long fallback sends content first, then a concise replacement control message with the existing inline keyboard; the control ID is persisted; failures use stable diagnostics.
- L6: new tests exercise no-target, rejection, delete-not-confirmed, state-clear failure, rollback failure, state-read failure, Forbidden, and multi-chat isolation.

## Stage 3 — Test-first implementation
Added `tests/test_control_message_remediation.py`; updated `tests/test_single_active_control_message.py` expectations for the new delete codes and helper behavior.

## Stage 4 — Verification evidence
| # | Class | What ran | Result |
|---|---|---|---|
| 1 | E3 | `python3 -m pytest -q tests/test_single_active_control_message.py tests/test_control_message_remediation.py tests/test_handlers.py tests/test_app.py tests/test_startup_policy.py tests/test_bootstrap_logging.py tests/test_bootstrap.py` | 165 passed, exit 0 |
| 2 | E4 | `python3 -m pytest -q --timeout=60` (one complete invocation) | 3618 passed, 60 subtests passed in 367.75s, exit 0 |
| 3 | E1 | `python3 -m compileall -q bot automation tools tests main.py` | exit 0 |
| 4 | E1 | `python3 -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| 5 | E1 | `python3 -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613` | exit 0 |
| 6 | E1 | `python3 -m pip_audit -r requirements-dev.txt` | No known vulnerabilities found, exit 0 |
| 7 | E1 | `python3 tools/check_quality_gates.py` | G1-G7 PASS, `quality gates: OK`, exit 0 |
| 8 | E1 | `git diff --check` / `git diff --cached --check` | exit 0 / exit 0 |

## Stage 5 — Code quality / self-review
- L1 marker is written before delete/send and removed only by successful active-state persistence or an explicit safe failure path; surviving marker blocks automatic replacement.
- L2 file lock is sidecar-only and process-scoped; no distributed service or schema change.
- L3 ref-counted lock entries are removed only after the last holder/waiter leaves and the lock is unlocked; no await between the check and removal.
- L4 type-first classifier keeps all unsafe cases fail-closed; explicit permission phrases only.
- L5 content is delivered first, then a concise control message with the existing keyboard; failure branches record stable diagnostics.
- No secrets, no Mini App changes, no unrelated message deletion, no commit/push/PR/deploy/CI.

## Stage 6 — Delivery gate
- Status: `PARTIAL` — L1-L6 implementation/tests and runbook are complete; the Notion `قائمة` update is BLOCKED because no Notion MCP tool, `NOTION_INTEGRATION_KEY`, CLI, or page URL is available in this runtime.
- Notion: **NOT UPDATED**; no success claimed. Ready-to-apply text is in the final report.
- Git: no commit, push, merge, PR, deployment, or CI trigger.

---

# PROGRESS — OHB2-SINGLE-ACTIVE-CONTROL-MESSAGE-L5-AMBIGUOUS-SEND-FAILURE-REMEDIATION (2026-12-19)

## Stage 1 — Task intake and requirements contract

| Field | Value |
|---|---|
| Task ID | `OHB2-SINGLE-ACTIVE-CONTROL-MESSAGE-L5-AMBIGUOUS-SEND-FAILURE-REMEDIATION` |
| Type | narrow review-finding N1 fix (L5 long-content fallback) |
| Objective | Retain the uncertainty marker when the control-message send outcome is ambiguous; clear it only for definitive rejection. |
| In scope | `bot/control_message.py`, `bot/handlers.py`, N1 tests, runbook/progress. |
| Out of scope | L1–L4/L6 changes, Mini App, commits/push/PR/deploy/CI, production APIs. |

### Baseline
- Branch: `main`; HEAD: `12e23a25690a40402c71212ad50f5334ff9f32cb`; base tree `5e1da1073323814b6015dfa797142660d3012afa`.
- Pre-task candidate tree verified as `68ad42332d4d9cab5f16e9fd5531c5d729f7263f`.
- Existing 7 modified + 4 untracked files preserved; no staged changes.

### Acceptance criteria
1. `NetworkError`, `TimedOut`, `RetryAfter`, and unknown send exceptions retain `control_message_replacement`.
2. Definitive `BadRequest`/`Forbidden` rejections clear the marker.
3. Subsequent `/start` and `/chat` fail closed while the marker remains.
4. Successful control send/persist clears the marker.
5. Persistence failure after a possibly accepted send retains uncertainty when rollback is not confirmed.
6. No unrelated messages are deleted; Arabic text/keyboard/callback behavior unchanged.
7. Focused, relevant, full tests and quality gates recorded; docs updated; Notion attempted honestly.

## Stage 2 — Failure-path trace
- Marker is written by `begin_control_message_replacement` before deleting the old message and before `send()`.
- `long_content_failed` occurs before any control send; marker is cleared.
- `control_replacement_failed` is produced by the `/chat` long fallback after content delivery.
- New classification is type-based: `BadRequest` (checked before its `NetworkError` superclass) and `Forbidden` are definitive; `NetworkError`/`TimedOut`/`RetryAfter`/unknown are ambiguous.
- `ControlMessageError` now carries `definitive_send_rejection`; `replace()` clears the marker only for `long_content_failed` or a definitive control rejection.
- Persistence failure with failed rollback keeps the marker (existing L1 behavior preserved).

## Stage 3 — Implementation
- `bot/control_message.py`: added `is_definitive_send_rejection()`, `ControlMessageError.definitive_send_rejection`, and narrowed `_SEND_FAILURE_CLEARS_REPLACEMENT` to `long_content_failed`.
- `bot/handlers.py`: wraps control-send exceptions with the type-based definitive flag.
- `tests/test_control_message_remediation.py`: parameterized ambiguous/definitive tests, subsequent-command blocking, unrelated-message preservation, and long-fallback persistence/rollback failure.

## Stage 4 — Verification evidence
| # | Class | What ran | Result |
|---|---|---|---|
| 1 | E3 | `python3 -m pytest -q tests/test_control_message_remediation.py -k 'long_fallback or control_replacement'` | 9 passed, exit 0 |
| 2 | E3 | `python3 -m pytest -q tests/test_control_message_remediation.py tests/test_single_active_control_message.py` | 52 passed, exit 0 |
| 3 | E3 | relevant handler/app/bootstrap suite (172 tests) | 172 passed, exit 0 |
| 4 | E4 | `python3 -m pytest -q --timeout=60` (one complete invocation) | 3625 passed, 60 subtests passed in 342.84s, exit 0 |
| 5 | E3 | `python3 -m pytest -q tests/test_control_message_remediation.py` | 32 passed, exit 0 |
| 6 | E1 | `python3 -m compileall -q bot automation tools tests main.py` | exit 0 |
| 7 | E1 | `python3 -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| 8 | E1 | `python3 -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613` | exit 0 |
| 9 | E1 | `python3 -m pip_audit -r requirements-dev.txt` | no known vulnerabilities, exit 0 |
| 10 | E1 | `python3 tools/check_quality_gates.py` | G1–G7 PASS, exit 0 |
| 11 | E1 | `git diff --check` | exit 0 |

## Stage 5 — Code quality / self-review
- Type checks are used; no broad string matching for send classification.
- `BadRequest` is checked before `NetworkError` (PTB 22.8 hierarchy confirmed).
- No unknown message deletion; no change to callback/Mini App paths; successful send/persist unchanged.
- Residual: Telegram cannot guarantee exactly-once; ambiguous outcomes require operator recovery. `/chat` handler converts lifecycle failure into a recorded display failure; `/start` propagates the lifecycle error.

## Stage 6 — Delivery gate
- Status: `PARTIAL` — implementation/tests/docs complete; Notion update blocked.
- Notion: **NOT UPDATED**. No Notion MCP tool, `NOTION_INTEGRATION_KEY`, Notion CLI, or target page URL is available in this runtime; the «قائمة» page could not be read or searched.
- Git: no commit, push, merge, PR, deployment, or CI trigger.

**OHB2-SOLID-R1-FINAL-REVIEW-FINDINGS-REMEDIATION (2026-12-24) — ✅ IMPLEMENTED_AND_VALIDATED (محليًا؛ النشر غير مأذون).** معالجة نتائج المراجعة المستقلة النهائية `OHB2-SOLID-R1-FINAL-INDEPENDENT-REVIEW`‏ (F-01 MEDIUM؛ F-02/F-03 LOW) على الأساس `origin/main@ca23caa` (شجرة العمل مطابقة محتوىً له؛ HEAD الجلسة `97fbe76` دون تبديل فرع)، دون أي تغيير في سلوك runtime أو ملكية SQLite. **F-01:** أُضيفت الحوامل المعاد تسميتها `_attachment_store`/`_staging_db`/`_intake_store` إلى `DB_HOLDER_ATTRS` في `tests/test_db_thread_affinity.py` مع 3 snippets خطرة مخصصة لكل حامل + اختبار صريح `test_renamed_db_holder_attrs_are_recognized` (تأكيد حضور + `touches_db=True` لكل اسم) + snippet آمن لاسم مشابه (`_staging_root`) ضد الإيجابيات الكاذبة؛ طفرة إزالة `_staging_db` أسقطت اختبارين (exit ‏1). **F-03:** في `test_T6` بـ `tests/test_def011_fs_offload.py` استُبدل قياس `hasattr(store, "_db")` الميت (نتيجته لم تكن تُؤكَّد أصلًا) بتأكيدين حقيقيين: حوامل المخزن == `["_staging_db"]` ولا نسخة `Database` بين وسائط دالة العامل — بلا استبدال أسماء أعمى (‏`_staging_db` شرعي على خيط الحلقة)؛ طفرة إعادة `self._db` أسقطت الاختبار (exit ‏1). **F-02:** في `bot/attachment_store.py` استُبدل مرجع `bot.app.APP_REAPER` غير الموجود بالموضع الموثّق فعليًا `bot/app.py:236` (بناء `AttachmentReaper`) — توثيق فقط. **التحقق (Python 3.11.2 محليًا؛ 3.13 غير متاح محليًا ويغطيه CI):** ‏thread-affinity ‏22 passed؛ ‏def011+attachment r1/r2/r3+ports ‏108 passed؛ ‏reaper-affinity ‏4 passed؛ المجموعة الكاملة 3719 passed + 60 subtests (277.55s)؛ pyflakes/compileall/quality-gates G1–G7/`git diff --check` كلها exit ‏0. الدلتا مقابل main ‏3 ملفات (+108/−4). لا commit/push/PR/merge؛ الإغلاق الرسمي لنتائج المراجعة يحتاج تحققًا مستقلًا لاحقًا ولا يُدّعى هنا. Notion «قائمة» محدّث (‏«txtme» لم تُمس).

**OHB2-SOLID-R1-F06-F07-REMEDIATION (2026-12-24) — ✅ IMPLEMENTED_AND_VALIDATED (محليًا؛ النشر غير مأذون).** معالجة ملاحظتي المراجعة المستقلة على معالجة F-01/F-02/F-03 (لقطة الأساس `4848cf8` = ‏`main` المنشور؛ شجرة الجلسة مطابقة له عند البدء)، اختبارات/ماسح فقط دون أي تغيير إنتاجي. **F-06:** ‏`_attachment_store` أُزيل من التصنيف العام القائم على الاسم وحده؛ التصنيف الآن حسب الفئة المالكة في `tests/test_db_thread_affinity.py` — اشتقاق من تعليقات `__init__` (أنواع بورتات الـ Database: `AttachmentStore`/`AttachmentStagingStore`/`AttachmentIntakeStore`/`Database`) + سجل موثّق (`AttachmentReaper._attachment_store` مباشر؛ `OutboxWorker._attachment_store` غلاف `StagingStore` ‏FS ‏غير مباشر) + اختبار اتساق يربط السجل بأسلاك الإنتاج الفعلية (`bot/attachments.py`/`bot/outbox.py`/`bot/app.py`) + ‏fallback متحفظ للفئات غير الموثّقة. الكشف الحقيقي (`_staging_db`/`_intake_store` والمسارات المباشرة) باقٍ كما هو ومُثبت بطفرات. **F-07:** ‏T6 في `tests/test_def011_fs_offload.py` بلا أي ربط بالاسم `_staging_db` — مساعد دلالي `_worker_boundary_violations` (مسار/قطع بايت/سقف `int` فقط وبلا أي `Database`) + T6c (وسيط `Database` مرفوض) + T6d (محاكاة إعادة تسمية خاصة عبر `__getattr__` تبقى خضراء) + توقيع `_write_to_path` في T6b. **الطفرات (نسخ معزولة):** حذف `_staging_db` أسقط اختبارين؛ حذف مدخل الغلاف أعاد الـ FP وأسقط 3؛ تمرير `Database` كـ cap أسقط T6 (`cap`)؛ إعادة تسمية إنتاجية كاملة أبقت T6/T6b/T6c خضراء. **التحقق (Python 3.11.2؛ 3.13 غير متاح محليًا):** المجموعة الكاملة 3725 passed + 60 subtests؛ pyflakes/compileall/quality-gates G1–G7/`git diff --check` كلها exit ‏0. الدلتا مقابل `4848cf8`: ملفا اختبار فقط (+407/−43) (+ هذا الإدخال). لا commit/push/PR/merge؛ الإغلاق يحتاج مراجعة مستقلة أخرى. Notion «قائمة» محدّث.

**OHB2-SOLID-R1-F06-F07-FINDINGS-CLEANUP (2026-12-24) — ✅ IMPLEMENTED_AND_VALIDATED (محليًا؛ النشر غير مأذون).** تنظيف نتائج مراجعة الدلتا المستقلة على لقطة الأساس `ade302a` (شجرة `f9b8c9b` مطابقة عند البدء، شجرة نظيفة) — اختبارات فقط، صفر تغيير إنتاجي. **F06-01/F06-02 (الخيار A — تفعيل الاشتقاق):** وُجد `_derive_holders` ميتًا فعليًا (`_walk_class` لا يستدعيه؛ الحالتان فارغتان والتصنيف كان يمرّ بالـ fallback) ففُعّل بربطه بمسار بناء `_Index` (+ `posonlyargs`) مع بقاء السجل الموثّق مُهيمنًا عند التعارض والـ fallback المتحفظ للغامض؛ أُضيف snippetان يثبتان الاشتقاق وحده (اسم حامل مخصص ببورت `AttachmentStore` يُكشف، و`_attachment_store` بتعليق `StagingStore` في فئة غير مسجّلة لا يُصنّف مباشرًا) + اختبار `test_annotation_derived_holder_classification`. **F07-01:** أعيدت كتابة T6d بالاكتشاف الديناميكي بالهوية (قيمة `__dict__` هي الـ Database) بلا أي اسم حرفي، مع رفض صريح لتسريب Database بعد التسمية؛ ووُسّع T6c بأنواع غير صالحة. **الطفرات (نسخ معزولة):** حذف تسجيل مباشر أسقط اختبارين؛ حذف مدخل غلاف OutboxWorker أسقط 3؛ فصل الاشتقاق أسقط اختباراته الثلاثة؛ تبديل أسلاك app إلى Database أسقط اختبار الاتساق؛ إعادة تسمية إنتاجية `_staging_db→_renamed_db` أبقت عائلة T6 خضراء (4 passed)؛ تسريب Database كسقف (قبل/بعد التسمية) أسقط T6. **التحقق (Python 3.11.2؛ 3.13 غير متاح محليًا):** المجموعة الكاملة 3728 passed + 60 subtests؛ pyflakes/compileall/quality-gates G1–G7/`git diff --check` exit ‏0. الدلتا مقابل `ade302a`: ملفا اختبار (+75/−11) + هذا الإدخال. لا commit/push/PR/merge؛ الخطوة التالية مراجعة دلتا مستقلة منفصلة. Notion «قائمة» محدّث.
