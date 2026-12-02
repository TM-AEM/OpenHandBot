# OHB2 — R7 WP-02 / D-04: Approved Design Record (2026-11-30)

**Record ID:** `OD-R7-D04-APPROVED-DESIGN-20261130`
**Date:** 2026-11-30
**Mode:** **design-only**. No DDL, no migration, no live schema, no application integration.
**Authorization source:** owner approval of recommendation #5 in
`OHB2-PHASE1-OWNER-DECISION-PACK` (conditional approval of Schema v4; `AUTH-03 = A1`;
`LIFECYCLE-04 = short TTL with explicit invalidation`; `INTEGRATION-05` deferred).
**Status:** `PARTIAL` — three sub-decisions recorded, one narrow value missing and left blocked.

> This record grants **no** implementation, migration, operational or publication authorization.
> It is not an independent review and not an acceptance of anything else.

---

## 1. What the owner decided

| Decision | Owner choice | State now |
|---|---|---|
| `OD-R7-D04-SCHEMA-01` | **Conditional approval** of the Schema v4 design | Design approved **with conditions**, not implementation-ready |
| `OD-R7-D04-AUTH-03` | **A1** | Recorded |
| `OD-R7-D04-LIFECYCLE-04` | **Short TTL + explicit invalidation** | Direction recorded; **exact value missing** |
| `OD-R7-D04-INTEGRATION-05` | **Deferred** | Not authorized |

---

## 2. Conditions carried over from the v4 decision pack

From `docs/reviews/OHB2-R7-WP02-D04-SCHEMA-V4-OWNER-DECISION-PACK-20261126.md` §1.2, §1.4, §10:

1. **Installer / recovery protocol** must exist (repeat and partial install currently **FAIL**;
   only a one-shot clean install is supported).
2. **Application integration design** must be specified before any code lands.
3. **Independent review** must occur before integration.

Design correctness and isolated SQL validation are supported by executed evidence **within the
stated SQL/application boundary** (`:419-451`); they do not prove application behaviour
(`APPLICATION_NOT_IMPLEMENTED`, `APPLICATION_INTEGRATION_NOT_TESTED`).

---

## 3. `AUTH-03 = A1`

`A1` is the pre-cycle authorization mode identified in the v4 pack (`§3.5`, `:230-244`): a
WP-01-equivalent authorization helper evaluated **before** the review cycle starts, rather than
`A2`'s exact `bound_review_id` binding.

Recorded as the selected mode. **Not implemented**, **not tested** against application code
(`A1/A2 current authorization … Partially / Not tested`, `:339`).

---

## 4. `LIFECYCLE-04` — partially resolved, one value blocked

| Item | State |
|---|---|
| TTL policy shape | **Short TTL + explicit invalidation** (owner) |
| Exact TTL seconds/invalidations | **`BLOCKED_ON_VALUE`** — no authoritative value exists |

**Missing values (do not guess):**

| Missing item | Why it cannot be chosen here |
|---|---|
| Exact TTL duration (seconds) | The v4 pack records `TTL and system-invalidation semantics … Pending OD-R7-D04-LIFECYCLE-04`, `No`, `Not selected/tested` (`:342`); no other authoritative artefact states a number |
| Definition of the "system invalidation" event (trigger + who calls it) | Same gap; the pack's residual `R-07` says "No separate system-invalidation event" (`:467`) |

Both must be selected explicitly by the owner before any lifecycle code or test can be written.

---

## 5. `INTEGRATION-05` — deferred

Deferred until: (a) the installer/recovery protocol is designed, (b) `LIFECYCLE-04` has an exact
value and invalidation definition, (c) an independent review of the design exists.

No application integration is authorized. No `reserve_conversation_review` change is authorized.

---

## 6. Explicit non-authorizations

- No DDL, no `CREATE TABLE`, no migration, no live-schema creation or alteration.
- No application code, handler, worker, or test touching a `d04`/canary schema is authorized.
- No publication, commit, push, CI, or deployment.
- No reopening of the closed `D-05`/`FIND-02` provenance items.

---

## 7. Next evidence needed

1. Owner value for **exact TTL** and the **invalidation trigger**.
2. A written installer/recovery design (idempotent install, partial-install recovery).
3. Design-level independent review (`E6`) of the v4 + A1 + lifecycle design.
