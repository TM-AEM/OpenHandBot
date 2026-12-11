# OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR — Independent Review

**Task ID:** `OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW`
**Date:** 2026-12-11
**Verdict:** **`BLOCKED`** — the technical review was completed and found no implementation
defect, but **E6 independence cannot be established**: the reviewer is the same agent, session,
workspace, runtime identity and artifact directory that performed the implementation. Per
`AGENTS.md` §17/19 this is a self-review and must not be reported as independent review.

---

## 1. Review target and identity

| Field | Value |
|---|---|
| Repository | `TM-AEM/OpenHandBot` — `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Workspace | `/workspace/OpenHandBot` |
| Branch | `main` |
| HEAD (reviewed) | `55d05fa98c650d7b118188ccb25d9aef8321da5c` |
| Tree (reviewed) | `81b10cf030e7a1ce7abd519a8497015d7666ab13` |
| Working tree | clean (`git status --porcelain` = 0 entries) at start **and** end |
| Target commit exists | `git cat-file -t 55d05fa…` → `commit` |
| Published state | At the time of review, GitHub `main` = `55d05fa…` / tree `81b10cf…` (verified in the preceding synchronization task via authenticated GitHub API; **not re-queried in this read-only review** to avoid credential use) |
| Implementation report | `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md` — present, 566 lines, no placeholders |

The current workspace **is** the required repository and exact commit. There was no substitution
of another clone, branch or snapshot. The review therefore proceeded on the pinned target.

---

## 2. Independence assessment — E6 NOT ESTABLISHED

| Criterion for E6 (`AGENTS.md` §19) | Evidence in this session | Met? |
|---|---|---|
| Separate identity | Reviewer `id -un` = `root`, git identity `TM-AEM <t4289326@gmail.com>` — identical to implementation agent | **NO** |
| Separate session | Same conversation/session; implementation tool calls and review tool calls share one transcript | **NO** |
| Separate workspace | Same `/workspace/OpenHandBot`, same working tree | **NO** |
| Separate runtime | Same Python 3.11.1, same `.venv`, same artifact dir `…2f8a7d30-…` (implementation logs readable from reviewer) | **NO** |
| Read-only scope | Enforced for this review: no source/test/doc/dependency edits; only this report created | YES |
| Pinned target | `55d05fa…` verified by hash | YES |
| Findings with severity + file:line | See §8 | YES |
| Disposition | See §9 | YES |

**Conclusion:** `E6 NOT ESTABLISHED`. Per `AGENTS.md` the correct label is
`INDEPENDENT_REVIEW_BLOCKED`. The technical work below is a **strict self-review**; it must not be
used as E6 evidence for acceptance or closure. An organizationally separate reviewer with a fresh
identity, workspace and checkout is required to produce valid E6 evidence.

---

## 3. Scope and files inspected

- `AGENTS.md` (full), the complete implementation report (§1–§15), and
  `/workspace/MINI-APP-REMOVAL-REPORT-20261209.md` (predecessor report).
- Complete commit delta `e331581..55d05fa` (140 files; 69 deletions; 69 insertions of which the
  production portion is comments/docstrings only).
- Runtime code paths: `bot/app.py` (`BOT_COMMANDS`, handler registration, `build_application`),
  `bot/config.py`, `bot/deletion.py`, `bot/handlers.py`, `bot/files.py`, `bot/file_browser.py`,
  `main.py`, `start.sh`.
- Tooling/config: `requirements.txt`, `requirements-dev.txt`, `pytest.ini`,
  `tools/check_quality_gates.py`, `.github/workflows/{ci,verify,f02-review}.yml`.
- Tests: deleted web modules (via `git show e331581:…`), rewritten modules, ported invariants,
  fixture cleanup, `_mutation_harness.py`.
- Operational docs: all eight listed in report §7 plus `docs/quality/QUALITY-WORKFLOW.md` §11.2.

---

## 4. Removal completeness — results

Independent checks (not string-search-only; code paths inspected above):

| Check | Command / inspection | Result |
|---|---|---|
| `MINI_APP_*` env reads in `bot/`, `main.py`, `automation/`, `tools/` | recursive grep | **0** |
| `bot.web` imports anywhere | recursive grep | **0** |
| `WebAppInfo` / `web_app` buttons in `bot/`, `main.py` | recursive grep | **0** |
| ASGI/uvicorn/FastAPI server in runtime | grep + `start.sh` inspect | **0** (only removal-note comments remain) |
| `/app` command in `BOT_COMMANDS` / `HELP_TEXT` | `bot/app.py` lines 60–86 | **absent** |
| `mini_app` fields in `Config` | `bot/config.py` | **none** |
| `web_sessions` SQL in `bot/` | grep excluding comments | **0** |
| `TestClient` in `tests/` | grep | **0** |
| `bot/web/` directory, `tests/frontend/`, `docs/MINI_APP.md` | filesystem | **absent** |

**ACTIVE residual count = 0.** The removal is complete at executable level. All remaining textual
hits fall into the report's documented HISTORICAL / FALSE-POSITIVE buckets (§12): task tags
`OHB2-MINIAPP` on the still-live remote-deletion feature, the `bot/db.py:1804` `web_sessions`
epoch analogy, OpenHands `/app-conversations` API paths, the in-string `run_in_threadpool` scanner
fixture, and removal notes in configs/workflows. I independently confirmed each of these
classifications against the source; none is ACTIVE.

`bot/deletion.py:78` retains `http_status` on `DeletionResult` with a comment saying it was used
in Mini App responses; it is still populated at lines 104/151/157/176/197/207/256 and passed by
`tests/test_wp03_handler_outcome_and_send_guards.py:453`. No consumer reads it. This is inert
data metadata, not Mini App functionality — classified **FALSE POSITIVE / harmless residue**, not
a blocker. See finding IR-04.

---

## 5. Preservation of unrelated bot functionality

The focused regression run I reproduced (§7) covers: Telegram commands/keyboards, conversations
and repositories, SQLite, OpenHands integration, jobs/workers, authorization, notifications, and
Arabic/RTL string handling. All passed. The full suite also passed.

Specific checks:
- Handler registration in `bot/app.py` lines 149–181 retains the full bot command/callback set
  (`chat`, `start`, `help`, `notifications`, `attachments*`, `outbox*`, `updates*`, `list:`, `open:`,
  `copy:`, `full:`, `txt:`, `status:`, `newchat`, `delete:` …). No bot surface was dropped with the
  Mini App.
- `open_conversation` / foreign-owner refusal survives in
  `tests/test_automatic_prompt_routing.py::test_foreign_owner_open_does_not_set_destination` and
  `tests/test_f1_tombstone_enforcement.py::test_bot_ownership_still_enforced_when_not_deleted`.
- The one deleted *bot-level* test from the web module
  (`test_telegram_open_denied_sets_no_destination_and_no_upstream`) asserted no destination and no
  protected fetch; its destination half survives, but no surviving test asserts `list_calls == 0`
  on foreign-owner `open_conversation`. This is a **coverage ،not behaviour** gap — finding IR-03.

No evidence of broken polling, conversations, repositories, OpenHands jobs, authorization, SQLite,
outbox/workers, notifications or Arabic/RTL behaviour was found.

---

## 6. Failure-by-failure audit of the 197 baseline failures

I recomputed the per-file failure counts independently from `baseline_full.log`:

| Module | Baseline failures | Report §3 row | Match |
|---|---|---|---|
| test_a2_conversation_authz.py | 48 | 48 | ✅ |
| test_audit_remediation_f01_f07.py | 41 | 41 | ✅ |
| test_a2_cost_numeric.py | 32 | 32 | ✅ |
| test_batch_c_integration.py | 21 | 21 | ✅ |
| test_aud02_aud03_input_bounds.py | 17 | 17 | ✅ |
| test_aud04_pagination_bounds.py | 13 | 13 | ✅ |
| test_batch_b_integration.py | 6 | 6 | ✅ |
| test_f02_f03_f05_f06_remediation.py | 4 | 4 | ✅ |
| test_doc_code_parity.py | 3 | 3 | ✅ |
| test_automatic_conversation_refresh.py | 3 | 3 | ✅ |
| test_a2_gate.py | 2 | 2 | ✅ |
| nine single-failure modules | 1 each | 1 each | ✅ |
| **Total** | **197** | **197** | ✅ |

- The report's sum is arithmetically correct; the classification into "obsolete Mini App
  expectation" vs "genuine environment defect" (autopush git helper) is consistent with the
  observed errors (`NameError: make_app`, `NameError: MiniApp`, `mini_app_url kwarg`, schema count
  29, git credential.helper global value).
- Fixes address causes: obsolete web-layer tests were deleted or retargeted to surviving layers;
  none was converted to `skip`/`xfail`. I verified **0** added skip/xfail markers in the commit
  delta.
- Rewritten tests exercise real surviving code: `test_a2_cost_numeric.py` targets
  `bot/messages._finite_number` + `format_cost`; `test_aud04_pagination_bounds.py` keeps 4 DB-layer
  guards; the two ported watch tests are at `tests/test_handlers.py:830` and `:845`.
- **Six `test_batch_c_integration` cases:** the predecessor report (§12 item 1) used the number
  "six" loosely; the actual module had **25** test functions, of which **21** failed at baseline and
  **4** passed. The implementation deleted the entire module. I verified all four passing ones:
  - `test_cost_route_missing_metrics_is_all_none` — deleted web route; no producer remains. Correct.
  - `test_unwatch_unavailable_conversation_via_route_returns_ok` — web route; correct to remove.
  - `test_reconcile_discard_loses_cas_race_returns_conflict` — route-level CAS; the underlying DB
    invariant survives in `test_outbox_concurrency_28c.py::test_set_outbox_status_if_in_cannot_resurrect_discarded`.
  - `test_telegram_open_denied_sets_no_destination_and_no_upstream` — **bot-level** assertion;
    destination half survives, "no protected fetch" half does not (IR-03).
  The report §5.2 describes the module as "(22)" tests — an inaccurate count (25), see IR-02.

No test was found that passes without testing its claim, except the weak coverage gap IR-03.

---

## 7. Independent verification performed

All commands were run from `/workspace/OpenHandBot` on `55d05fa…` with a clean tree, with
`PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider` so the review did not write into the repo.

| # | Command | Result | Exit |
|---|---|---|---|
| 1 | `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| 2 | `python3 tools/check_quality_gates.py` | `quality gates: OK` | 0 |
| 3 | `git diff --check` | no output | 0 |
| 4 | `.venv/bin/python -m pytest -p no:cacheprovider --co -q` | **4160 tests collected** | 0 |
| 5 | focused run: 16 modules covering repaired areas + bot invariants | **510 passed** in 110.96s | 0 |
| 6 | `.venv/bin/python -m pytest -p no:cacheprovider -q --tb=line -rf` (full suite) | **4159 passed, 1 skipped** in 1091.65s (18:11) | 0 |
| 7 | `python3` read of `coverage.json` (implementation artifact) | statements=14570, missing=1680, 88.4695% → report's "88%" is accurate | n/a |
| 8 | `git status --porcelain` after all checks | **0 entries** | 0 |

This **independently reproduces** the implementation-reported headline numbers: 4159 passed /
1 skipped / 0 failed, collection 4160, coverage 88%, static checks clean. It does **not** reproduce
the prior `1082 passed` focused run verbatim (different module set), but my 510-test run on the
same repaired areas passes. CI (E5) remains unrun; these are local runs.

---

## 8. Findings

### IR-01 — E6 independence cannot be established

- **Severity:** `HIGH` (blocks the review objective, not the implementation)
- **Location:** review process; evidence in §2
- **Observed:** same agent/session/workspace/runtime/identity as implementation.
- **Why it matters:** using this as E6 evidence would violate `AGENTS.md` §19 and misrepresent
  evidence class. It would let an unverified self-review be treated as independent acceptance.
- **Correction:** assign an organizationally separate reviewer with a fresh checkout and identity;
  have them re-run §7 commands and issue their own report.
- **Files:** none (process).
- **Verification:** a distinct reviewer identity/session appears in a new review report.
- **Type:** process-only.

### IR-02 — Report records stale Git state relative to the reviewed commit

- **Severity:** `LOW`
- **Location:** `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md` §1 (line 22, 37–49) and §15 (line 15 of that section)
- **Observed:** report says `HEAD e331581…`, "no commit made", "no push", "Untracked 1". The
  reviewed commit `55d05fa…` is itself the commit that added the report and was pushed; the tree is
  now clean with 0 untracked. The statements were true when written but are false in the published
  version.
- **Why it matters:** an auditor reading the published report sees a commit hash and publication
  state that contradict the commit containing the report.
- **Correction:** add a dated addendum: "Updated by the later synchronization task: HEAD is now
  `55d05fa98c650d7b118188ccb25d9aef8321da5c`, pushed to GitHub `main`; §1.2/§15 describe the
  pre-sync state at time of writing." Do not rewrite history sections (they are evidence).
- **Affected files:** that report only.
- **Verification:** `git rev-parse HEAD` and GitHub API branch head both equal the new hash.
- **Type:** documentation-only.

### IR-03 — One bot-level assertion lost when the web test module was deleted

- **Severity:** `LOW`
- **Location:** deleted `tests/test_batch_c_integration.py::test_telegram_open_denied_sets_no_destination_and_no_upstream`
  (this test passed at baseline)
- **Observed:** it asserted that a foreign-owner `open_conversation` sets no destination **and**
  makes no protected fetch (`client.list_calls == 0`, `client.read_calls == 0`). Surviving
  `tests/test_automatic_prompt_routing.py::test_foreign_owner_open_does_not_set_destination`
  asserts no destination and no pending outbox but does not assert zero upstream fetch;
  `tests/test_f1_tombstone_enforcement.py::test_bot_ownership_still_enforced_when_not_deleted`
  asserts only the refusal message.
- **Why it matters:** a meaningful bot-layer invariant (fail closed before any protected read) is
  no longer explicitly guarded. Risk is coverage regression, not a current bug — production code
  was not changed in this path and the full suite passes.
- **Correction:** add a bot-level test using `FileFlowClient(conv_owner="someone-else")`, call
  `h.open_conversation`, assert no destination/awaiting, refusal message, and
  `client.list_calls == 0 and client.read_calls == 0`.
- **Affected files:** `tests/test_automatic_prompt_routing.py` or `tests/test_f1_tombstone_enforcement.py`.
- **Verification:** new test passes on `55d05fa…`; full suite still 0 failures.
- **Type:** test-only (no production change).

### IR-04 — Inert `http_status` field retained on `DeletionResult`

- **Severity:** `INFO`
- **Location:** `bot/deletion.py:78` (field), populated at lines 104, 151, 157, 176, 197, 207, 256
- **Observed:** comment says the field "was used in deleted Mini App responses"; it is still set but
  no code reads `.http_status`.
- **Why it matters:** harmless residue that could be mistaken for an active web API contract; no
  functional impact.
- **Correction (optional):** either drop the field and its assignments, or reword the comment to
  "kept for internal classification; not exposed by any interface". If dropped, add no compatibility shim.
- **Affected files:** `bot/deletion.py`, and `tests/test_wp03_handler_outcome_and_send_guards.py:453` if dropped.
- **Verification:** `grep -rn '\.http_status' bot/ main.py` → 0 reads; suite stays green.
- **Type:** code/comment change; **not required** for removal completeness (classified FALSE POSITIVE).

---

## 9. Disposition

- **Implementation correctness:** no CRITICAL, HIGH or MEDIUM implementation defect found.
  LOW: 2 (IR-02, IR-03). INFO: 1 (IR-04). Process HIGH: 1 (IR-01).
- **E6:** **NOT ESTABLISHED**. This document is a strict self-review, not independent evidence.
- **Acceptance / closure:** not granted. Owner acceptance (E7), CI (E5), independent review (E6),
  deployment and Notion update remain outside what this review can confirm.

---

## 10. Limitations and unverified claims

- GitHub `main` equality was verified in the prior task, not re-queried here (credential use
  deliberately avoided); the hash is recorded from that verification.
- CI (E5), Python 3.13 matrix leg, and E6 were not performed.
- The predecessor report's claim that 197 == "six batch_c tests" is internally inconsistent with
  the actual 21 failures / 25 definitions; reconciled in §6.
- The implementation report's §13 Notion BLOCKED status was not independently testable here (no
  tool available to this reviewer either).

---

## 11. Git inventory and confirmation

| Field | Value at review start | Value at review end |
|---|---|---|
| Branch | `main` | `main` |
| HEAD | `55d05fa98c650d7b118188ccb25d9aef8321da5c` | same |
| Tree | `81b10cf030e7a1ce7abd519a8497015d7666ab13` | same |
| `git status --porcelain` | 0 entries | 1 entry — `?? docs/reviews/…INDEPENDENT-REVIEW-20261211.md` (this report) |
| Local branches | `main` only | `main` only |

This review created **only** this report file. It was created after commit `55d05fa…`, so it is
the sole working-tree change; HEAD and the tree of the reviewed commit are unchanged. Committing it
would require a separate authorized action and is **not** performed here. No source, test,
dependency, config or implementation report was edited. No stage, commit, push, merge, rebase, PR,
CI, deploy, branch switch, reset, clean, stash or force operation was performed. No secrets,
production DB or live Telegram/OpenHands service was used.
