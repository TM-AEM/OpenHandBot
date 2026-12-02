# OHB2-F04 — Owner Closure and CI Residual Investigation (2026-11-30)

**Task ID:** `OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION`
**Verdict:** **`DONE`** — F-04 closed on owner authorization with cited CI evidence; QW-P18 record corrected; both residuals resolved from source
**Scope of the authorization:** F-04 closure only. No other closure, commit, push, PR, merge, deploy, CI rerun, dependency install or environment change.

> This report is not an independent review, not owner acceptance of anything else, and not a
> publication action.

---

## 1. Baseline Git state

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 20 / 14 |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` |

Pre-existing modifications, untracked reports, ignored files and `.openhands/` were preserved. No clean, reset, checkout or stash.

---

## 2. F-04 closure

### 2.1 Where

| Item | Value |
|---|---|
| Authoritative tracking record | `.agent/PROGRESS.md` (per `AGENTS.md` §9) |
| Added block | `.agent/PROGRESS.md:6852-6864` |
| Status wording used | `CLOSED — OWNER-ACCEPTED` (existing vocabulary + owner decision) |
| Method | **append-only**; the earlier line 6837 `F-04: لسه BLOCKED (دليل CI مطلوب)` is left intact as historical text |

No other file was edited for the closure. The dated reconciliation report
(`docs/reviews/OHB2-PHASE1-BACKLOG-...-20261130.md:65`) still shows `BLOCKED_EVIDENCE`; it is a
historical artefact and was deliberately **not** rewritten.

### 2.2 Evidence cited in the closure

Run identity re-verified in this session by read-only API:

| Field | Value |
|---|---|
| Run | `46358191391` |
| Workflow / event / branch | `CI` / `push` / `main` |
| Head SHA | `1296e15399d077aa355b0a23ad87a263c847996a` (**current `main` HEAD**) |
| Status / conclusion | `completed` / **`success`** |
| Artifact | `coverage-json-py3.11-attempt1`, 101,652 bytes, `expired: false` |

| Leg | Result | Ratchet |
|---|---|---|
| `Tests & lint (3.11)` | **4474 passed**, 77 warnings, 115.38s | **PASS** `baseline=14226/15980 → current=14208/15958` |
| `Tests & lint (3.13)` | **4474 passed**, 77 warnings, 154.64s | **PASS** `baseline=14237/15980 → current=14219/15958` |
| `Frontend tests (Node)` | success | — |

This satisfies the F-04 definition used in the backlog: *"Python 3.11/3.13 CI matrix and
coverage-ratchet evidence"*. No workflow was rerun or dispatched.

---

## 3. QW-P18 record (historical correction)

| Item | Fact |
|---|---|
| Published commit | `738f167c2f1eac047816e6aaa68f172b7167f61f` (`ci: add Python 3.11 coverage diagnostics`) |
| Its own CI run | `46346818540` — **`failure`** |
| Failing detail | `2 failed, 4481 passed` on 3.13; 3.11 **cancelled** (fail-fast); ratchet **skipped** on both legs; **0 artifacts** |
| Cause | the commit introduced `continue-on-error: true` at `ci.yml:139`, which the repository's own guard test forbids |
| Repair | `c0f4579` (`fix(ci): repair QW-P18 diagnostics without weakening the ratchet guard`) — run `46351932697` **success** |
| Later green run | `46358191391` at `1296e15` — applies to **that** commit only |

**Conclusion:** `738f167` is **published but not CI-VERIFIED**. A later green run does not
retroactively validate it. No Git ref or publication state was changed.

---

## 4. Residual investigation 1 — `TimeoutError` in `test_f02_M1_anyio_fail_after_during_write`

**Result: RESOLVED (evidence-based). Not attributed to flakiness.**

Source comparison `git diff 738f167 1296e15 -- tests/test_def011_fs_offload.py`:

| At `738f167` (failed) | At `1296e15` (passed) |
|---|---|
| `call_later(0.15, release.set)` before task creation | task created first; `call_later(0.5, release.set)` after the worker entered |
| `while not entered.is_set(): await anyio.sleep(0)` **inside** `with anyio.fail_after(0.05)` | same wait moved **outside** `fail_after`, guarded by a generous `_F02_TIMEOUT` startup deadline |
| If the worker thread did not start within 50 ms, `fail_after` raised `TimeoutError` | the 50 ms cancel window starts only after `entered` is set |

Root cause: a **test-design race**. On a loaded CI runner the 50 ms budget expired before the
worker thread began writing, so `anyio.fail_after` raised `TimeoutError` — exactly the reported
`FAILED ... - TimeoutError`. The fix landed in `1296e15` (bundled with the reply-button removal).

The test passes in run `46358191391` (part of the 4474 passed). No local pytest was run.

---

## 5. Residual investigation 2 — exact nine-test delta (4483 → 4474)

Method: static AST extraction of `def/async def test_*` per file at both commits, plus evaluation
of `@pytest.mark.parametrize` argvalues (literal lists and module-level constants) to expand to
node-ID counts. Estimated totals `4480 → 4471` (delta **−9**) against observed `4483 → 4474`
(delta **−9**); the constant offset of 3 is identical at both commits, so the delta is fully
accounted for.

| File | Change | Node IDs |
|---|---|---|
| `tests/test_automatic_prompt_routing.py` | **new file** (reply button removed) | **+14** |
| `tests/test_b06_file_routing.py` | 5 `test_reply_prompt_*` removed | **−5** |
| `tests/test_f1_tombstone_enforcement.py` | `BOT_READ_HANDLERS` lost the `("reply", "reply:c1", "edit", …)` row → `test_bot_handler_blocked_when_tombstoned` −4 (4 `TOMBSTONE_STATES`) and `test_bot_handler_ok_when_not_deleted` −1 | **−5** |
| `tests/test_wp03_handler_outcome_and_send_guards.py` | `_DISPLAY_SITES` lost `("reply_prompt", h.reply_prompt, "reply:A")` → `test_display_site_operational_failure_is_transient` −4 (4 `exc` values) and `test_display_site_expected_rejection_is_ignored` −3 (codes 404/403/410) | **−7** |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | `_CALLERS` lost `reply_prompt` (−2 parametrized) and the standalone `test_identity_upstream_does_not_permit_reply_prompt` removed (−1) | **−3** |
| `tests/test_chat_command_last_accessed.py` | `test_reply_selection_updates_last_accessed` removed | **−1** |
| `tests/test_manual_polling_handler_outcome_coverage.py` | `test_reply_prompt_records_durable_completed` removed | **−1** |
| `tests/test_wp07_f1_notification_failure.py` | `test_reply_prompt_notification_failure_preserves_commit` removed | **−1** |
| `tests/test_batch_c_integration.py` | `test_telegram_reply_prompt_denied_…` → `test_telegram_open_denied_sets_no_destination_and_no_upstream` | **0** (rename) |
| `tests/test_wp07_atomic_state_outcome.py` | `test_reply_prompt_is_atomic_on_outcome_failure` → `test_open_conversation_is_atomic_on_outcome_failure` | **0** (rename) |
| **Net** | | **−9** |

Not caused by collection errors, skipped jobs or cancelled runs: both runs collected the full
suite (`738f167`: `2 failed, 4481 passed`; `1296e15`: `4474 passed`, 0 skipped).

**Not determinable statically:** the three items in the constant offset (e.g. tests generated by
mechanisms outside the AST model). They are identical at both commits and do not affect the delta.

---

## 6. Checks performed

| Check | Command | Result |
|---|---|---|
| Baseline Git | `git rev-parse`, `git status --porcelain --ignored`, `git diff --shortstat` | §1 |
| Green run identity | `gh run view 46358191391 --json …` | success at `1296e15` |
| Artifact | `gh api …/runs/46358191391/artifacts` | 1 artifact, not expired |
| Ratchet lines | `gh run view … --job <id> --log \| grep coverage-ratchet` | PASS on both legs |
| Failing run | `gh run view 46346818540 --json …` | failure, 0 artifacts |
| Test source diff | `git diff 738f167 1296e15 -- tests/test_def011_fs_offload.py` | §4 |
| Whole-tree test delta | AST script over `git ls-tree` + `git show` | §5 |
| Constant diffs | `git diff … -- tests/test_f1_… tests/test_sw04_… tests/test_wp03_…` | §5 |
| Guard-test cause | `git show <rev>:.github/workflows/ci.yml \| grep continue-on-error` | present only at `738f167` |

Not performed: pytest, installation, venv, network beyond read-only GitHub API, CI rerun,
dispatch, commit, push, staging, branch/reflog mutation, DB access.

---

## 7. Changed-file manifest

| Path | Type | Purpose |
|---|---|---|
| `.agent/PROGRESS.md:6852-6864` | append-only block | F-04 `CLOSED — OWNER-ACCEPTED` + QW-P18 record |
| `docs/reviews/OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION-20261130.md` | new | this report |

No source, test, workflow, config, schema or Mini App file was touched.

---

## 8. Final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified / untracked | 20 / 14 | 20 / 15 (this report) |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` | `1560 insertions(+), 87 deletions(-)` (+14 = the append-only block) |

---

## 9. Remaining blockers

| # | Item | Note |
|---|---|---|
| 1 | The three-item static offset in §5 | identical at both commits; does not affect the −9 delta |
| 2 | QW-P18 publication label | owner decision: record as "published, superseded by `c0f4579`" rather than CI-verified |
| 3 | Other `F-04` identifiers in other series | untouched and out of scope |

`DEF-011`, `D-05`, `FIND-02` and every other open item are unchanged by this task.
