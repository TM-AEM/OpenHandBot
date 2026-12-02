# OHB2 — Phase 1 Backlog Reconciliation and Next Work Package (2026-11-30)

**Task ID:** `OHB2-PHASE1-BACKLOG-RECONCILIATION-AND-NEXT-WORKPACKAGE`
**Mode:** READ-ONLY reconciliation (one new report is the only artifact)
**Verdict:** `RECONCILED_WITH_DISCREPANCIES` — one locally actionable package identified
**Independent reviews:** NOT STARTED · **Owner acceptance:** NOT CLAIMED · **CI:** NOT RUN

---

## 1. Baseline (Phase 0)

| Item | Value |
|---|---|
| Repo | `/workspace/project/OpenHandBot` |
| Branch | `main` |
| HEAD / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Refs / backup | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 19 / 5 |
| Diffstat | `1527 insertions(+), 87 deletions(-)` |
| Python | 3.13.15 — **pytest / telegram / httpx / starlette NOT installed** (only `pip` in site-packages) |

Pre-existing modified set preserved untouched: `.agent/PROGRESS.md`, `bot/app.py`,
`bot/config.py`, `bot/db.py`, `bot/handlers.py`, `bot/keyboards.py`, `bot/outbox.py`,
`bot/review/authorization.py`, `bot/update_outcomes.py`, `bot/web/services.py`,
`docs/OPERATIONS_RUNBOOK.md`, `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md`,
`tests/test_auto_reviews_db.py`, `tests/test_conversation_deletion.py`,
`tests/test_def011_a_option_b_limits.py`, `tests/test_def011_fs_offload.py`,
`tests/test_handlers.py`, `tests/test_review_authorization_revalidation.py`,
`tests/test_review_config.py`. Untracked preserved: F-01 L2 report, D-05 provenance
report, `test_f01_l2_legacy_null_recovery.py`, `test_f01_operator_recovery.py`,
`test_f02_f03_f05_f06_remediation.py`. `.openhands/` not touched.

### 1.1 Evidence classes used below

| Tag | Meaning |
|---|---|
| `[V]` | Verified in this session by command |
| `[R]` | Taken from an existing report (path cited), not re-executed |
| `[P]` | Taken from `.agent/PROGRESS.md`, not re-executed |

---

## 2. Discrepancies between the task brief and current repo evidence

| # | Brief says | Repo evidence | Resolution |
|---|---|---|---|
| D1 | "QW-P18 … still unpublished" | `[V]` `origin/main` = `HEAD` = `1296e15`; `[R]` `OHB2-QW-P18-PUBLISH-P17-CI-DIAGNOSTICS-REPORT-20261130.md` verdict **`PUBLISHED_TO_MAIN`** (commit `738f167`, fast-forward, API-verified) + follow-up fix `c0f4579`. | QW-P18 is **published**; only the **CI run outcome** is unverified. The "unpublished" note is stale. |
| D2 | "QW-P0 accepted and verified" | `[V]` `docs/quality/` contains **only** `COVERAGE-BASELINE.md`; `AGENTS.md` has **0** references to the six-stage workflow. | QW-P0 (contract + templates) is **NOT present** in the repo. |
| D3 | "QW-P1 completed with notes" | `[V]` `pytest.ini` has no `timeout`, no `filterwarnings`; `requirements-dev.txt` has **no `pytest-timeout`**. | QW-P1 is **NOT present** in the repo. |
| D4 | "F-07..F-12" (as continuation of F-01..F-06) | `[V]` Four distinct `F-` numbering series exist in this repo (see §3.4). The most recent series (C) stops at F-06; the only complete F-07..F-12 set is series (A). | Reported explicitly; mapping given in §3.4. No guessing. |
| D5 | "PRs #7/#8/#9" | `[V]` only PR #7 is evidenced (`OPEN`, `31dec52`, "untouched"). No local record of #8/#9 was found. | #7 reconciled; #8/#9 marked **UNVERIFIED**. |

---

## 3. Deduplicated inventory

### 3.1 Series C — current local remediation findings (F-01..F-06)

| ID | Scope | Status | Evidence | Gate / blocker |
|---|---|---|---|---|
| `F-01 L2` | Legacy `processed_updates.outcome IS NULL` operator recovery | `IMPLEMENTED_LOCAL / VERIFICATION_PARTIAL` | `[R]` F-01 L2 report (38 tests) + `[P]` 36/36 stdlib probe | pytest unavailable; not published |
| `F-02` | `REVIEW_ENABLED=1` ⇒ `ConfigError` (fail-closed) | `DONE_LOCAL` | `[P]` 31/31 probe | pytest unavailable |
| `F-03` | Single-read bulk deleted-conversation lookup; last sync sleep removed from review delivery | `DONE_LOCAL` | `[P]` 31/31 + 12/12 probes | pytest unavailable |
| `F-04` | Python 3.11/3.13 CI matrix + coverage-ratchet evidence | `BLOCKED_EVIDENCE` | `[R]` QW-P3 assessment §1.1 (single env-only failure) | **Needs remote CI** — not authorized |
| `F-05` | 64-byte callback guard + long-ID fallback; Mini-App-disabled limitation preserved | `DONE_LOCAL` | `[P]` 31/31; text asserts `/chat` + full ID, no `/app` when disabled | pytest unavailable |
| `F-06` | DEPRECATED/TEST-ONLY labels on three duplicate entry points | `DONE_LOCAL` | `[P]` tests added | pytest unavailable |

### 3.2 Series A — DEF-011 review findings (F-01..F-12), from `[R] OHB2-DEF011-F03-INDEPENDENT-REVIEW-REPORT.md:275-280`

| ID | Severity | Finding | Current state |
|---|---|---|---|
| `F-07` | MEDIUM | Read-then-send race: target read before outbox insert | `[P]` "outbox insertion verifies the routing target at the acceptance boundary (CAS)" — implemented; pytest unverified |
| `F-08` | LOW | Expired `reply` fallback ignores `routing_paused`, leaves stale row | `[P]` "expired reply is consumed when routing continues and rejected when routing is paused" — implemented; pytest unverified |
| `F-09` | MEDIUM | Doc defect: report says five `to_thread`, code has six | `[R]` `OHB2-WP07-DEF011-F03-IMPLEMENTATION-REPORT.md:78` still records `grep -c` = 5; no correction notice found for this row |
| `F-10` | LOW | NAV post-decision update sits outside the F-03 notice | `[R]` scope-drift note; informational, no code impact |
| `F-11` | INFO | BATCH04 stale reference | `[R]` resolved — dated correction notice present |
| `F-12` | INFO | Earlier `GENUINELY` report stale for HEAD | `[R]` superseded; no action |

### 3.3 Master defect/work-package matrix (`[R] OHB2-MASTER-BACKLOG-RECONCILIATION-AND-NEXT-TASK-REPORT.md:136-215`)

| Classification | Items |
|---|---|
| **COMPLETE_ACCEPTED** | `DEF-007`, `DEF-008`, `DEF-012`, `NEW-DEF-02`, `NEW-DEF-05`, `NEW-DEF-08` (under `OD-WP05-ACCEPT-01`, `OD-WP08-ACCEPT-01`) |
| **COMPLETE_WITH_NOTES** (no acceptance) | `DEF-003`, `DEF-004`, `DEF-005`, `DEF-018`, `DEF-019`, `NEW-DEF-01`, `NEW-DEF-04`, `WP-02`, `WP-03`, `WP-09` |
| **COMPLETE_NOT_ACCEPTED** | `DEF-009`, `DEF-013`, `DEF-017`, `NEW-DEF-07`, `WP-06` Part 1 |
| **PARTIAL** | `DEF-002` (Part 2 absent), `DEF-011` (A absent, B/C present), `NEW-DEF-03` (durable-intent), `WP-04`, `WP-07`, `WP-08` |
| **BLOCKED_OWNER_DECISION** | `DEF-001`/`WP-01` (`OD-01`,`OD-03`), `DEF-006` (`OD-04`), `DEF-010` (`O-5`..`O-7`), `NEW-DEF-06` |
| **BLOCKED_EXTERNAL** | `DEF-015`, `DEF-016`, `WP-10`, `Stage B`, `HOST-01`, `HOST-02`, Enzonic SFTP, `H1`, `MT-2` — all `OD-05` |
| **DEFERRED** | `DEF-014` (Mini App freeze), `D-04b` (numeric repo ID), `D-07` (design only), `DEF-011-D6` |

`[V]` `callback_refs` is absent from `bot/` → confirms `DEF-010` Part 2 is genuinely not
implemented (schema remains 17).

### 3.4 The four `F-` series (numbering collision)

| Series | Origin | Range | Where |
|---|---|---|---|
| A | DEF-011 F-03 independent review | F-01..F-12 | `docs/reviews/OHB2-DEF011-F03-INDEPENDENT-REVIEW-REPORT.md` |
| B | Post-publication web/security audit | F-01..F-07 | `tests/test_audit_remediation_f01_f07.py` header |
| C | Current local remediation (this phase) | F-01..F-06 | `.agent/PROGRESS.md:6824-6837` |
| D | Mini-App/Stage-B doc review | F-03..F-09 | `.agent/PROGRESS.md:5213-5220` |

**F-07..F-12 exist only in series A.** Any future task must name the series to avoid
re-work.

### 3.5 Quality-workflow (QW) program — actual repo state

| Item | Claimed | `[V]` Actual | Evidence |
|---|---|---|---|
| QW-P0 contract + templates | Accepted | **ABSENT** | `docs/quality/` = 1 file; `AGENTS.md` 0 matches |
| QW-P1 timeout + warning policy | Completed | **ABSENT** | no `pytest-timeout`; no `filterwarnings`/`timeout` in `pytest.ini` |
| WP-1 coverage ratchet | Done | **PRESENT** | `pytest-cov==7.1.0`, `docs/quality/COVERAGE-BASELINE.md`, CI ratchet block `ci.yml:59-90` |
| WP-2 thread-affinity guard | Done | **PRESENT** | commit `eeca67a` |
| WP-4 branch triggers | Done | **PRESENT** | `.github/workflows/verify.yml` on `agent/**`, `openhands-workspace-*` |
| WP-5 docs consistency | Done | **PRESENT** | commit `1985dbd` |
| QW-P18 publish | "Unpublished" | **PUBLISHED** | `738f167`, `c0f4579`; `origin/main` = HEAD |
| QW-P18 CI outcome | — | **UNVERIFIED** | `[R]` run `46346818540` (`CI`, `main`, `738f167`) was `in_progress` when P18 closed; no result recorded, no remote evidence authorized here |

### 3.6 Provenance / external / PR items

| Item | Status |
|---|---|
| `WP-03/D-05` | `BLOCKED` — 0/6 dependencies; D-05 content absent from all 10,090 git blobs |
| `FIND-02` | `BLOCKED` / `NOT_MODIFIED` |
| `PR #7` | `OPEN` at `31dec52`; untouched; merge/CI authorization absent |
| `PR #8`, `PR #9` | **UNVERIFIED** — no local record |
| `Stage B` / `HOST-01` / `HOST-02` / SFTP / `H1` | `BLOCKED_EXTERNAL` (`OD-05`); Enzonic live server protected |
| GitHub Actions / Vite maintenance | No open item found beyond QW-P18; **UNVERIFIED** as a named backlog entry |

---

## 4. Category disposition

| Category | Items |
|---|---|
| **Locally complete awaiting tests** | `F-01 L2`, `F-02`, `F-03`, `F-05`, `F-06`, series-A `F-07`/`F-08` |
| **Owner decision / publication pending** | `DEF-001`, `DEF-006`, `DEF-010`, `NEW-DEF-06`, `PR #7`, QW-P0/QW-P1 authorization, `QW-P18` CI confirmation |
| **Provenance / external evidence blocked** | `WP-03/D-05`, `FIND-02`, `F-04`, `DEF-015`, `DEF-016`, `WP-10`, Stage B, HOST/SFTP/H1, MT-2 |
| **Locally actionable** | **QW-P0B** (contract + templates + `AGENTS.md` alignment), series-A `F-09` correction notice |
| **Stale / duplicate / closed** | series-A `F-11`, `F-12`; series-D `F-05`..`F-09` (closed); `DEF-007/008/012`, `NEW-DEF-02/05/08` (accepted); duplicate `F-` numbering (§3.4) |

**Tests vs. probes.** No item in this repo currently has pytest evidence for the
post-`1296e15` work. `[V]` `.pytest_cache` holds 4,518 nodeids with `lastfailed = {}`,
but **0** nodeids for `test_f01_l2_*` or `test_f02_f03_*` — that run predates those files.
`.coverage` is dated 2026-11-30 05:07. All recent claims rest on stdlib probes and
`compileall`, not on pytest.

---

## 5. Recommended next package

### `OHB2-QW-P0B-QUALITY-WORKFLOW-CONTRACT-AND-AGENTS-ALIGNMENT`

**Why this one.** It is the only Phase-1 item that is (a) unblocked by owner decisions,
(b) independent of provenance and remote CI, (c) verifiable with **zero** environment
mutation (no install, no pytest, no network), and (d) a **prerequisite** for the
independent-review phase — the rule "a same-runtime self-check or sub-agent is not an
independent review" must exist in the repo contract before any review begins.

**Scope (docs-only, 3–5 files, no code/config/dependency/CI change)**

| Phase | Work |
|---|---|
| 1 | `docs/quality/QUALITY-WORKFLOW.md` — six stages, each with required artifact, owner of the gate, and the evidence rule; explicit "self-check ≠ independent review". |
| 2 | Templates for stages 1, 2, 4, 6 (requirements contract, impact map, verification matrix, delivery-gate checklist) under `docs/quality/templates/`. |
| 3 | `AGENTS.md` update: link the contract, map its §2 workflow onto the six stages, add the independence rule, and correct §1 to the **real** commands (pytest, pyflakes, node tests, pip-audit, bandit, `--cov`); do **not** list `pytest-timeout` until QW-P1 lands. |
| 4 | Consistency check: `AGENTS.md` §1 command list ⊆ `requirements-dev.txt` + `pytest.ini` reality. |

**Acceptance criteria**

1. `docs/quality/QUALITY-WORKFLOW.md` exists and names all six stages with their gates.
2. Four templates exist and are referenced from the contract.
3. `AGENTS.md` links the contract and contains the independence rule verbatim.
4. Every command in `AGENTS.md` §1 is executable from the repo's declared dependencies — verified by `grep`, no invented tool.
5. No change outside `docs/quality/**` and `AGENTS.md`; `git diff --stat` shows only those paths.
6. No pytest, no install, no network. Verification = file inspection + `grep` assertions.

**Explicitly out of scope:** QW-P1 (`pytest-timeout`), `F-09` correction notice (separate
small docs task), any code, CI, dependency, schema, or Mini App change.

**Runner-up (deferred):** `OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY` — would land
`UNVERIFIED` today because verifying it needs `pytest-timeout` installed, which is
prohibited in the current environment.

---

## 6. Owner decisions still needed

| # | Decision | Blocks |
|---|---|---|
| 1 | **QW-P18 CI outcome**: authorize reading the `CI` workflow run (or a `workflow_dispatch`) to record pass/fail | `F-04`, QW-P18 closure |
| 2 | **F-04**: remote CI matrix evidence for 3.11/3.13 + ratchet | `F-04` |
| 3 | `OD-01`, `OD-03` | `DEF-001`/`WP-01`, `NEW-DEF-06` |
| 4 | `OD-02` | `WP-04` Part 2 |
| 5 | `OD-04` + `D-12` | `DEF-006`, `DEF-011-A` |
| 6 | `OD-05` | `DEF-015`, `DEF-016`, `WP-10`, Stage B, HOST/SFTP/H1 |
| 7 | `O-5`..`O-7` | `DEF-010` Part 2 (`callback_refs`) |
| 8 | **PR #7** merge/CI authorization (and identity of #8/#9) | publication of six-file CI candidate |
| 9 | QW-P0/QW-P1 authorization (docs/tooling scope) | the recommended package |

---

## 7. Confirmations

- **`WP-03/D-05` untouched**: no reconstruction attempted, no provenance re-derived, no
  search of exhausted sources repeated.
- **`FIND-02` untouched**: `NOT_MODIFIED`.
- **No independent review started**; none is claimed. The recommended package explicitly
  precedes the review phase.
- **No owner acceptance, CI success, publication, or deployment is claimed** in this report.
- **No Git mutation**: no staging, commit, push, fetch, pull, branch/ref/reflog change,
  stash, reset, clean, rebase, PR, merge, deploy, release, or Autopush.
- **No environment mutation**: no install, venv, download, or external API call.

---

## 8. Final Git state

| Item | Value |
|---|---|
| Branch / HEAD / tree | `main` / `1296e153…` / `04f793b…` (unchanged) |
| Refs / backup | 19 / 3 (unchanged) |
| Staged / deleted / ignored | 0 / 0 / 8 (unchanged) |
| Modified / untracked | 19 / 6 (only this report is new) |
| Diffstat | `1527 insertions(+), 87 deletions(-)` (unchanged) |

The only addition is this report. All pre-existing modified, untracked and ignored content
was preserved byte-for-byte.
