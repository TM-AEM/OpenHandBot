# Template 3 — Verification Evidence and Delivery Gate

> Supports **Stage 4** and **Stage 6** of [`../QUALITY-WORKFLOW.md`](../QUALITY-WORKFLOW.md).
> One row per acceptance criterion. Never move a claim to a higher evidence class than
> the run it actually had.

## 1. Evidence matrix

| # | Acceptance criterion | Class (`E0`–`E8`) | What was actually run / inspected | Result | Command or artefact |
|---|---|---|---|---|---|
| 1 | | | | `PASS` / `FAIL` / `UNVERIFIED` / `BLOCKED` | |

Class reference: `E0` source inspection · `E1` static checks · `E2` stdlib probe ·
`E3` focused pytest · `E4` full pytest · `E5` CI · `E6` independent review ·
`E7` owner acceptance · `E8` publication.

## 2. Commands and real results

Record verbatim, including exit codes and counts.

```text
$ <command>
<real output>
```

For any command not run, record why:

| Command | Not run because | Status |
|---|---|---|
| `python -m pytest -q` | pytest not installed; installation not authorized | `UNVERIFIED` |

## 3. Changed-file manifest

| Path | Task-owned? | Change | Lines (+/-) |
|---|---|---|---|
| | yes / no (pre-existing) | | |

## 4. Final Git state

| Item | Baseline | Final | Delta |
|---|---|---|---|
| Branch / `HEAD` / tree | | | |
| Refs / backup refs | | | |
| Staged / modified / untracked / deleted / ignored | | | |
| `git diff --shortstat` | | | |

**Preservation proof:** state which pre-existing modified/untracked/ignored paths were
left untouched and how that was confirmed.

## 5. Unresolved risks and gaps

| Risk / gap | Impact | Owner of the next action |
|---|---|---|
| | | |

## 6. Delivery gate decision

| Question | Answer |
|---|---|
| All acceptance criteria met at their declared class? | yes / no |
| Full available verification green? | yes / no / `UNVERIFIED` |
| Diff limited to declared scope? | yes / no |
| Report complete (criteria, changes, verification, gaps, assumptions)? | yes / no |

**Status:** `DONE` / `PARTIAL` / `BLOCKED` — with the single sentence that justifies it.

> `DONE` requires every row above to be `yes`. If any row is `no` or `UNVERIFIED` for a
> required class, the status is `PARTIAL` or `BLOCKED`.

## 7. Handover

| Next action | Who | Preconditions |
|---|---|---|
| | | |

**Next stage:** [`04-independent-review.md`](04-independent-review.md) — only after Phase 1
closure, and only with a separate reviewer identity.
