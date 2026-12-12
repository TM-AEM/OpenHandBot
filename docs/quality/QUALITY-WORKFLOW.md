# OHB2 — Quality Workflow Contract

**Task ID:** `OHB2-QW-P0B-QUALITY-WORKFLOW-CONTRACT-AND-AGENTS-ALIGNMENT`
**Status:** authoritative for all change work in this repository
**Supersedes:** nothing. It formalises the six-stage workflow already used by the
QW-P0..QW-P18 series and referenced by `AGENTS.md`.
**Templates:** `docs/quality/templates/` (exactly four)

> This document is policy. It does not itself prove that any work item is done. Status
> claims are only valid when supported by evidence of the class defined in §4.

---

## 1. Purpose and scope

This contract defines **how** work is planned, executed, verified and closed in
OpenHandBot, and **what counts as evidence** at each step. It applies to every task:
fixes, features, refactors, documentation, CI and configuration work.

- `AGENTS.md` states the operating rules (priorities, safety, reporting format).
- This contract states the workflow and the evidence gates.
- The four templates in `docs/quality/templates/` are the copy-ready artefacts.

When the two conflict, `AGENTS.md` safety rules win; the workflow shape defined here
still applies.

---

## 2. Standing order: implementation closure before independent review

1. **Phase 1 — closure.** Every identified work item is implemented, verified with the
   best available evidence, and recorded with its residual gaps.
2. **Phase 2 — independent review.** Reviews start only after Phase 1 items reach a
   reviewable state. Reviews are performed by a **separate identity** (§5).

Do not start an independent review while known Phase 1 defects are still being fixed in
the same area; the review would certify a moving target.

---

## 3. The six stages

Each stage has a mandatory output. A stage may be marked `N/A` only with a written
reason in the task report.

### Stage 1 — Preflight and requirements contract

| Item | Content |
|---|---|
| **Purpose** | Establish the exact starting state and a testable definition of "done" before touching anything. |
| **Inputs** | Task statement, `AGENTS.md`, this contract, the relevant reports, `.agent/PROGRESS.md`, current Git state. |
| **Permitted actions** | Read-only inspection: `git status`, `git rev-parse`, `git diff`, `git log`, file reads, `grep`. |
| **Outputs / evidence** | Baseline record: repo path, branch, `HEAD`, tree, `HEAD@{0}`, refs/backups, staged/modified/untracked/deleted/ignored counts, diffstat; 2–6 acceptance criteria; explicit out-of-scope list; assumptions. |
| **Exit criteria** | Baseline recorded; every acceptance criterion is objectively checkable; the required evidence class for each criterion is named (§4). |
| **BLOCKED / PARTIAL** | If the baseline cannot be captured or the task is ambiguous beyond a conservative reading, stop and report `BLOCKED` with the missing input. Never start from an assumed state. |

Template: [`templates/01-task-intake.md`](templates/01-task-intake.md)

### Stage 2 — Design and impact mapping

| Item | Content |
|---|---|
| **Purpose** | Decide the smallest safe change and know every place it touches before editing. |
| **Inputs** | Stage 1 record; the code, docs or configuration being changed. |
| **Permitted actions** | Reading, `grep` for all usages, call-graph tracing, drafting the plan. No edits yet. |
| **Outputs / evidence** | Impact map (files, symbols, callers, tests, docs affected); chosen approach and rejected alternatives; risk list; ordered phases each independently verifiable. |
| **Exit criteria** | Every symbol to be renamed/changed has all its usages listed; every phase has a verification method; architectural constraints (one bot + ASGI process, one authoritative SQLite owner, existing outbox/workers only, no backup feature, no exactly-once claim, Autopush disabled) are respected or the conflict is reported. |
| **BLOCKED / PARTIAL** | If the change requires an architecture decision that is not approved, stop and report the decision needed. Do not implement around a pending owner decision. |

Template: [`templates/02-implementation-plan.md`](templates/02-implementation-plan.md)

### Stage 3 — Test-first implementation (where applicable)

| Item | Content |
|---|---|
| **Purpose** | Make the desired behaviour executable before or alongside the change. |
| **Inputs** | Stage 2 plan. |
| **Permitted actions** | Writing tests and code in the planned order, in small steps. |
| **Outputs / evidence** | New or updated tests that fail without the change and pass with it (or a documented reason why a test cannot be written, e.g. the code path is unreachable in the current wiring). |
| **Exit criteria** | Each behavioural change is covered by a test, or the gap is explicitly recorded with the reason and a manual verification procedure. |
| **BLOCKED / PARTIAL** | "Where applicable" covers documentation, policy and CI-only changes. It does **not** cover behaviour changes in `bot/` — those need a test or a recorded, justified gap. |

### Stage 4 — Risk-based verification

| Item | Content |
|---|---|
| **Purpose** | Spend verification effort where failure is most damaging, and state exactly what was and was not run. |
| **Inputs** | Changed-file manifest, risk list from Stage 2. |
| **Permitted actions** | Running the checks available in the current environment; recording each result verbatim. |
| **Outputs / evidence** | Evidence matrix by class (§4): what was inspected, what was statically checked, what was probed, which focused tests ran, whether the full suite ran, whether CI ran. |
| **Exit criteria** | Every acceptance criterion is mapped to an evidence entry; every unavailable check is marked `UNVERIFIED` or `BLOCKED` with the reason; no check is claimed at a class higher than it was actually run. |
| **BLOCKED / PARTIAL** | If a required class is unavailable (no pytest, no CI authorization, no separate reviewer), the task is `PARTIAL` at best. It is never `DONE` on a lower class alone unless the acceptance criterion itself was defined at that class. |

Risk tiers used in this repository:

| Tier | Applies to | Minimum evidence |
|---|---|---|
| High | data loss, SQLite schema/ownership, outbox/worker delivery, auth/authorization, secrets, migrations | focused tests + full suite, or CI |
| Medium | handlers, keyboards/callback payloads, config parsing, web endpoints | focused tests, or probes + inspection with the gap recorded |
| Low | documentation, comments, report-only artefacts | inspection + link/structure checks |

### Stage 5 — Code quality and simplification

| Item | Content |
|---|---|
| **Purpose** | Leave the change smaller and clearer than a first draft, without changing behaviour. |
| **Inputs** | The working diff. |
| **Permitted actions** | Removing redundancy, dead code and debug output; tightening names and comments; re-reading the full diff as a strict reviewer. |
| **Outputs / evidence** | Clean diff; no debug code, temp files, unused imports, TODO hacks or secrets; comment quality per `AGENTS.md` §5. |
| **Exit criteria** | Self-review of the full diff found nothing out of scope; behaviour unchanged by any simplification. |
| **BLOCKED / PARTIAL** | A self-review at this stage is **quality control, not independent review** (§5). |

### Stage 6 — Evidence-based delivery gate

| Item | Content |
|---|---|
| **Purpose** | Decide the honest status of the work and hand it over with a traceable record. |
| **Inputs** | All Stage 4 evidence; Stage 5 clean diff. |
| **Permitted actions** | Writing the report; updating `.agent/PROGRESS.md`; declaring status. |
| **Outputs / evidence** | Dated report with: status, acceptance criteria with evidence, changed-file manifest, commands and real results, final Git state, unresolved risks, assumptions, next step. |
| **Exit criteria** | Status vocabulary in §8 applied correctly; task-owned paths separated from pre-existing changes; final Git state equals baseline plus the declared task-owned diff. |
| **BLOCKED / PARTIAL** | If any acceptance criterion is unmet, the status is `PARTIAL` or `BLOCKED`. Never `DONE`. |

Template: [`templates/03-verification-evidence.md`](templates/03-verification-evidence.md)

---

## 4. Evidence classes

Evidence is classified. **A claim may only cite evidence of the class it actually has.**
Moving a claim up this table is a reporting defect.

| Class | Name | What it proves | What it does **not** prove |
|---|---|---|---|
| `E0` | Source inspection | The text/structure exists as read | Nothing executes correctly |
| `E1` | Static checks | Syntax and lint health (`pyflakes`, `compileall`, `git diff --check`) | Behaviour |
| `E2` | Stdlib probe | A specific code path behaves as asserted in an ad-hoc script | Test-suite health, coverage, regressions elsewhere |
| `E3` | Focused pytest | Named tests pass for the changed behaviour | The rest of the suite |
| `E4` | Full pytest | The whole suite passes in the current environment | CI matrix, other Python versions |
| `E5` | CI evidence | The `CI` workflow passed on the recorded commit | Owner acceptance |
| `E6` | Independent review | A separate identity reviewed the change read-only | Owner acceptance |
| `E7` | Owner acceptance | The owner accepted the work | Publication |
| `E8` | Publication / deployment | The change is live in the target environment | Correctness under production load |

Rules:

1. `E2` is **not** `E3`. A probe is never reported as "tests pass".
2. `E3` is **not** `E4`. Focused tests are never reported as "full suite green".
3. `E4` is **not** `E5`. A local run is never reported as CI.
4. `E6` is **not** `E7`. A review is never reported as acceptance.
5. `E7` is **not** `E8`. Acceptance is never reported as publication.
6. A **terminal-command hash is not a file-content hash.** Content claims require a hash
   of the file bytes, taken with a stated algorithm.
7. Unavailable evidence is written as `UNVERIFIED` (not run, reason known) or `BLOCKED`
   (cannot be run without a missing external input). Neither is ever written as `PASS`.

---

## 5. Independence rule

> **Self-review is not independent review.** A self-review, a re-read of your own diff, or a second pass by a sub-agent or helper
> running in the same runtime and under the same identity is **not** an independent
> review, and must never be described as one.

An independent review (`E6`) requires all of the following:

| Requirement | Meaning |
|---|---|
| **Separate identity** | A reviewer that is not the author: different agent identity, different conversation owner, or a human. A fresh conversation with the same owner identity and the same authorisation is **not** sufficient. |
| **Read-only scope** | The reviewer does not modify the tree under review; findings are reported, not fixed. |
| **Pinned target** | The exact commit/tree (or file hashes) under review is recorded. |
| **Traceable findings** | Each finding has an ID, severity, `file:line` evidence and a reproduction or reasoning trail. |
| **Disposition** | Every finding is marked fixed / accepted-risk / rejected, with the commit or reason. |
| **Separation statement** | The report states the reviewer identity and how separation was established. |

If no separate reviewer is available, the correct output is
**`INDEPENDENT_REVIEW_BLOCKED`** with the reason. A same-runtime review may be reported as
an *author self-review* (`E0`/`E1`-level quality control) — never as `E6`.

Template: [`templates/04-independent-review.md`](templates/04-independent-review.md)

---

## 6. Authorization boundaries

The following require **separate, explicit owner authorization** for each occurrence.
Absence of a prohibition is not authorization.

| Action | Requires |
|---|---|
| `git add` / commit / push / force-push | explicit authorization naming the branch and files |
| Pull request / merge / rebase of shared branches | explicit authorization |
| Release, deploy, Autopush activation | explicit authorization |
| Remote CI runs, workflow dispatch, reruns | explicit authorization |
| Reading external APIs or production systems | explicit authorization |
| Production database access, live Telegram/OpenHands/provider calls | explicit authorization |
| Adding secrets or changing auth/permission behaviour | explicit authorization |
| Dependency installation, venv creation, environment mutation | explicit authorization |
| Mini App / frontend scope | explicit authorization |
| Schema or migration changes | explicit owner decision (e.g. `O-5`..`O-7`) |

Standing constraints: one bot and ASGI process; one authoritative SQLite owner; use the
existing outbox and workers only; no application backup feature; no exactly-once Telegram
delivery claim; Autopush stays disabled/inactive.

---

## 7. Git state reporting and preservation

Every task report records:

**Baseline** (before any edit) and **final** (after the last edit):
repo root, branch, `HEAD`, tree, `HEAD@{0}`, refs count, backup refs count, staged /
modified / untracked / deleted / ignored counts, and `git diff --shortstat`.

**Preservation rules:**

1. Pre-existing modified, untracked and ignored files are **user property**. Never
   `git restore`, `checkout`, `reset`, `clean` or `stash` them.
2. Stage only task-owned files, by explicit path.
3. The report lists the task-owned changed files separately from the pre-existing dirty
   set, and states the delta in counts.
4. `.openhands/`, prior reports and backup refs are never modified or deleted.
5. A task whose diff touches paths outside its declared scope is `PARTIAL` until the
   extra paths are explained.

---

## 8. Status vocabulary

| Status | Meaning |
|---|---|
| `DONE` | Every acceptance criterion is met **at its declared evidence class**, the full available verification passes, and the report is complete. |
| `PARTIAL` | Work is usable but at least one criterion is unmet or at a lower evidence class than declared. |
| `BLOCKED` | Work cannot proceed without a missing external input (owner decision, provenance, CI authorization, separate reviewer, credentials). |
| `UNVERIFIED` | A specific check was not run; the reason is stated. Not a task status by itself. |

Additional review-status values: `INDEPENDENT_REVIEW_BLOCKED`,
`INDEPENDENCE_NOT_ESTABLISHED`, `NOT_REVIEWED`.

---

## 9. Blocked items and provenance discipline

| Item | Status | Rule |
|---|---|---|
| `WP-03 / D-05` (rename/transfer rejection) | **BLOCKED** — 0 of 6 dependencies have defensible pre-D05 provenance | Do not reconstruct from memory, do not copy mixed current files, do not re-run exhausted searches. Requires newly supplied, verifiable snapshots. |
| `FIND-02` (TOCTOU remediation) | **BLOCKED / NOT MODIFIED** | Cannot start until D-05 is closed. |

General rule: when historical evidence is missing, report the exact missing artefact and
stop. Guessing provenance is a reporting defect, not a shortcut.

---

## 10. Templates

Exactly four, each cross-linked here:

| # | Template | Supports |
|---|---|---|
| 1 | [`templates/01-task-intake.md`](templates/01-task-intake.md) | Stage 1 |
| 2 | [`templates/02-implementation-plan.md`](templates/02-implementation-plan.md) | Stage 2 (and Stage 3 planning) |
| 3 | [`templates/03-verification-evidence.md`](templates/03-verification-evidence.md) | Stages 4 and 6 |
| 4 | [`templates/04-independent-review.md`](templates/04-independent-review.md) | Phase 2 / `E6` |

---

## 11. Verification of this contract's own commands

Every command named in this contract and in `AGENTS.md` §1 must be executable with the
dependencies declared in `requirements-dev.txt` / `requirements.txt` and the
configuration in `pytest.ini`. If a tool is not declared, it must not be presented as
available; write `UNVERIFIED` instead.

Current reality (verified 2026-11-30):

| Command / tool | Declared in | Available here |
|---|---|---|
| `pytest`, `pytest-asyncio`, `pytest-cov` | `requirements-dev.txt` | not installed in this container |
| `pyflakes`, `pip-audit`, `bandit` | `requirements-dev.txt` | not installed in this container |
| `npm run build` / `npm run lint` (frontend scaffold) | `package.json` | Node v24.22.2 present |
| `gh run list` / `gh run view` | GitHub CLI | `gh` present; remote access requires authorization |
| `pytest-timeout` (QW-P1) | `requirements-dev.txt` | installed in `.venv`; configured in `pytest.ini` |

### 11.1 Machine-checkable gates

`tools/check_quality_gates.py` turns the parts of this contract that can be verified
mechanically into a single offline check. It is standard-library only, reads the tree and
writes nothing.

| Gate | Enforces |
|---|---|
| G1 | The six stages of §3 exist, once each, with their canonical names |
| G2 | Exactly the four templates of §10 exist and are referenced by this contract |
| G3 | `AGENTS.md` links this contract, states that self-review is not independent review, and requires a separate identity plus a read-only scope |
| G4 | Every Python module invoked with `python -m` in `AGENTS.md` §1, and every pytest plugin flag there, is declared in `requirements-dev.txt` / `requirements.txt`. OS tools (`node`, `gh`, `sh`, `pip`) are reported but not gated |
| G5 | Every relative markdown link in this contract, the templates and `AGENTS.md` resolves |
| G6 | The status vocabulary of §8 is intact, includes a review-gate status, keeps the `E6`/`E7`/`E8` distinction, and no template invents a competing status |
| G7 | `pytest.ini` matches the QW-P1 policy of §11.2: `timeout = 60`, `timeout_method = thread`, `filterwarnings` defaulting to a bare `error`, and exactly the three documented third-party `ignore:` exceptions with their exact message prefix and category. Broad (`ignore::DeprecationWarning`), undocumented, duplicated, re-categorised or module-scoped exceptions are rejected |

**Invocation:** `python3 tools/check_quality_gates.py` (add `--root PATH` to check another
checkout, `--json` for machine output, `--quiet` to print only failures).

**Exit behaviour:** `0` only when all seven gates pass; `1` when any gate has a finding (each
finding is printed as `gate  file:line: message`); `2` when the repository root cannot be
located.

**Limits:** it does not run tests, lint, SAST, CI, an independent review, owner acceptance
or publication. A green run means the documentation contract is internally consistent — it
is evidence class `E1` only, and never substitutes for `E3`–`E8`.

### 11.2 Timeout and warning policy (QW-P1)

| Rule | Value | Rationale |
|---|---|---|
| Per-test timeout | `timeout = 60` in `pytest.ini` | slowest measured test is 3.13s and the full suite takes 342–366s; 60s is ~19× the worst case, so a hang is caught without penalising a legitimately slow test |
| Timeout method | `timeout_method = thread` | no `SIGALRM` dependency, works with async tests and on Termux/Android as well as Linux CI |
| Scope | setup + call + teardown | a fixture hang is a hang |
| Overrides | `@pytest.mark.timeout(N)` only, with the reason recorded in the task report | raising the global value to hide a hang is forbidden |
| Warnings | `error` — any new warning fails the suite | preserves the zero-warning baseline achieved by the resource-hygiene work |
| Allowed exceptions | two `ignore:` entries, each scoped to an exact message prefix plus `DeprecationWarning` | they originate in third-party libraries (`anyio`, `python-telegram-bot`), not in repository code. The former `starlette.testclient` exception was removed with the dependency (OHB2-REMOVE-MINI-APP) |

Exception process for a new third-party warning: add an `ignore:` entry only with (a) the
exact message prefix, (b) the narrowest matching category, (c) a comment naming the library,
and (d) a line in the dated report. A blanket `ignore::DeprecationWarning` is not allowed.

Gate **G7** (§11.1) enforces this table mechanically: it fails on a changed `timeout` /
`timeout_method`, a missing or non-default `error` action, and any exception that is broad,
undocumented, duplicated, re-categorised or module-scoped. Changing the policy therefore
requires changing `pytest.ini`, this section and the gate's documented exception list
together — that coupling is deliberate.

---

## 12. Maintaining this contract

Changes to this document require the same workflow they describe: intake, plan,
verification (documentation class), and a dated report. A change here is a policy change
and must be listed in the task report as such.
