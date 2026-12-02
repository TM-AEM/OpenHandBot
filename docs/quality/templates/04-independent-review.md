# Template 4 — Independent Review

> Supports **Phase 2 / evidence class `E6`** of [`../QUALITY-WORKFLOW.md`](../QUALITY-WORKFLOW.md).
> A same-runtime self-check, a re-read of your own diff, or a sub-agent under the same
> identity is **not** an independent review. If separation cannot be established, use
> §8 of this template instead of filling §1–§7.

## 1. Reviewer identity and separation

| Field | Value |
|---|---|
| Author identity | |
| Reviewer identity | |
| Separation basis | different identity / different conversation owner / human reviewer |
| How separation was verified | |
| Reviewer permissions | read-only |

## 2. Target under review

| Item | Value |
|---|---|
| Branch / `HEAD` / tree | |
| File hashes (SHA-256) | |
| Task report reviewed | |

## 3. Scope of review

| In scope | Out of scope |
|---|---|
| | |

Read-only declaration: the reviewer did not modify the tree, tests, configuration or
reports.

## 4. Findings

| ID | Severity (CRITICAL / HIGH / MEDIUM / LOW / INFO) | File:line | Finding | Evidence / reproduction |
|---|---|---|---|---|
| R-01 | | | | |

Every finding must cite a file and line, and the evidence that supports it. No finding
without evidence.

## 5. Disposition

| ID | Disposition (fixed / accepted-risk / rejected / open) | Commit or reason |
|---|---|---|
| R-01 | | |

## 6. Review verdict

| Question | Answer |
|---|---|
| Independence established? | yes / no |
| Material findings unresolved? | yes / no |
| Verdict | `PASS` / `PASS_WITH_NOTES` / `FAIL` |

## 7. Owner acceptance (separate step — not granted by this review)

| Field | Value |
|---|---|
| Accepted? | yes / no / pending |
| Decision reference | e.g. `OD-…` |
| Conditions | |

> A review is `E6`. Acceptance is `E7`. Neither is publication (`E8`).

## 8. When no separate reviewer is available

Fill this section instead of §1–§7:

| Field | Value |
|---|---|
| Status | `INDEPENDENT_REVIEW_BLOCKED` |
| Reason | no separate reviewer identity available |
| What was done instead | author self-review (`E0`/`E1` quality control only) |
| What remains unproven | everything that only `E6` can establish |

Never label a same-identity pass as an independent review, and never claim owner
acceptance or publication on the strength of a self-review.
