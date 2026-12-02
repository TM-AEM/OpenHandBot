# Template 2 — Implementation Plan and Impact Map

> Supports **Stage 2** (and the planning half of **Stage 3**) of
> [`../QUALITY-WORKFLOW.md`](../QUALITY-WORKFLOW.md).
> Complete this before editing any file.

## 1. Chosen approach

One paragraph. State why this approach is the smallest safe change.

## 2. Rejected alternatives

| Alternative | Why rejected |
|---|---|
| | |

## 3. Impact map

| Path | Symbol / section | Change | Callers / consumers | Tests affected | Docs affected |
|---|---|---|---|---|---|
| | | | | | |

Every symbol that is renamed, removed or has its signature changed must list **all** its
usages, verified with `grep`.

## 4. Risk assessment

| Risk | Tier (High / Medium / Low) | Mitigation | Evidence class needed |
|---|---|---|---|
| | | | |

Tier definitions live in `../QUALITY-WORKFLOW.md` §3, Stage 4.

## 5. Phases

| # | Phase (one concern, independently verifiable) | Files | Verification method | Rollback |
|---|---|---|---|---|
| 1 | | | | |

Guideline: ~5 files / ~150 changed lines per phase. If a phase must be larger, say why.

## 6. Test plan (Stage 3)

| Behaviour | Test file | Test name | Fails before / passes after |
|---|---|---|---|
| | | | |

If a behaviour cannot be tested, record the reason and the manual verification steps.

## 7. Constraints that must not change

- Architectural constraints listed in the contract §6.
- Any file, decision or interface the owner marked approved/protected.

## 8. Acceptance criteria mapping

| Criterion (from Template 1 §7) | Phase that delivers it | Evidence class |
|---|---|---|
| | | |

**Next stage:** [`03-verification-evidence.md`](03-verification-evidence.md)
