# Template 1 — Task Intake and Requirements Contract

> Supports **Stage 1** of [`../QUALITY-WORKFLOW.md`](../QUALITY-WORKFLOW.md).
> Copy into the task report or `.agent/PROGRESS.md`. Fill every field; write `N/A` with a
> reason rather than leaving a field empty.

## 1. Identity

| Field | Value |
|---|---|
| Task ID | `OHB2-…` |
| Type | fix / feature / refactor / docs / CI / config |
| Requested by | owner / scheduled / continuation of `<task>` |
| Date | YYYY-MM-DD |

## 2. Objective

One paragraph: what must be true when this task ends.

## 3. Scope

| In scope | Out of scope |
|---|---|
| | |

## 4. Owner authorization

| Action needed | Authorized? | Reference |
|---|---|---|
| Local edits | yes / no | |
| Git commit / push | yes / no | |
| PR / merge | yes / no | |
| Remote CI | yes / no | |
| Dependency install / env change | yes / no | |
| Publication / deploy | yes / no | |

If any required action is not authorized, state the stop point here.

## 5. Dependencies and blockers

| Dependency | Status | Impact if missing |
|---|---|---|
| e.g. pre-D05 snapshots (`WP-03/D-05`) | `BLOCKED` | cannot reconstruct |
| e.g. separate reviewer identity | `BLOCKED` | review cannot start |

## 6. Baseline Git state

| Item | Value |
|---|---|
| Repo root | |
| Branch | |
| `HEAD` / tree / `HEAD@{0}` | |
| Refs / backup refs | |
| Staged / modified / untracked / deleted / ignored | |
| `git diff --shortstat` | |
| Pre-existing dirty paths (must be preserved) | |

## 7. Acceptance criteria

| # | Criterion (objectively checkable) | Evidence class required (`E0`–`E8`) |
|---|---|---|
| 1 | | |
| 2 | | |

## 8. Assumptions

List every conservative choice made without asking.

## 9. Standing constraints check

| Constraint | Respected? |
|---|---|
| One bot + ASGI process | |
| One authoritative SQLite owner | |
| Existing outbox / workers only | |
| No application backup feature | |
| No exactly-once Telegram claim | |
| Autopush disabled | |

**Next stage:** [`02-implementation-plan.md`](02-implementation-plan.md)
