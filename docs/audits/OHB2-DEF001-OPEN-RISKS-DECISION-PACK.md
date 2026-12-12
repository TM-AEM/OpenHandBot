# OHB2-DEF001 — Open Risks Decision Pack

- **Task ID:** `OHB2-DEF001-OPEN-RISKS-DECISION-PACK`
- **Date:** 2026-12-11
- **Mode:** read-only investigation and decision preparation
- **Verdict:** **DONE** (investigation complete; no implementation, release, or remote action)
- **Scope:** R-1 conversation identity validation, R-2 missing producer for batch state `rejected`, F-5 Telegram rejection notification.

This report prepares owner decisions. It does **not** approve implementation, release, independent review, owner acceptance, publication, or any Stage B work.

---

## 0. Executive decision summary

| Finding | Classification | Recommended disposition | Owner decision |
| --- | --- | --- | --- |
| **R-1** identity validation across lifecycle states | **Acceptable existing behavior + documentation gap** (not a confirmed defect under current write invariants) | Keep current routing behavior, correct the overclaiming docstrings, and add a read-only integrity audit; treat broader validation as a separately authorized defense-in-depth task | **Yes** — confirm the current amendment rule or authorize the narrower defense-in-depth option B |
| **R-2** no producer for batch state `rejected` | **Intentional reserved state + documentation gap** | Keep `rejected` reserved for Stage B; document it explicitly; do not create a producer now | **Yes** — confirm the reservation and that no producer is authorized before Stage B |
| **F-5** Telegram rejection notification | **Owner-approved policy under D-30** (not a defect) | Keep the single best-effort rejection reply; do not claim exactly-once or guaranteed delivery | **No for option A** (already D-30 policy); **Yes only if changing** to B/C/D |

The three findings do not require code changes for release readiness. They require explicit owner dispositions and documentation corrections. No recommendation in this report is implemented here.

---

## 1. Initial Git baseline

Repository identity and path:

- Repository: `TM-AEM/OpenHandBot`
- Local path: `/workspace/project/OpenHandBot`
- Branch: `main`
- HEAD: `9c8b47569efac773bdcab4dccbf6baa332ee6cd9`
- Tree: `f9b224b7de1e2714ead5c134f4f1a342b120fbf6`
- Upstream: `origin/main`
- Remotes: `origin https://github.com/TM-AEM/OpenHandBot.git` (fetch and push)

Initial working-tree status (`git status --porcelain=v1 -uall`):

```text
 M .agent/PROGRESS.md
 M bot/db.py
 M bot/handlers.py
 M docs/OPERATIONS_RUNBOOK.md
 M docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md
 M docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md
 M tests/test_ohb2_def001_conversation_scoped_unresolved.py
?? docs/audits/OHB2-DEF001-RELEASE-READINESS.md
?? tests/test_ohb2_def001_command_dispatch.py
?? tests/test_ohb2_def001_f5_acceptance_race.py
?? tests/test_ohb2_def001_handler_cancel.py
?? tests/test_ohb2_def001_reaper.py
```

Initial counts and diff:

- Staged: `0`
- Modified tracked: `7`
- Deleted: `0`
- Untracked: `5`
- Ignored entries: `289`
- Tracked diff: `7 files changed, 477 insertions(+), 52 deletions(-)`

These pre-existing changes were preserved exactly. This task added only the report file named in section 12.

---

## 2. Method and evidence classes

This task used only read-only source inspection and local stdlib/SQLite probes. No repository file other than this report was created or modified.

| Evidence class | Used? | Notes |
| --- | --- | --- |
| **E0** source inspection | Yes | Exact file/function/line references below. |
| **E1** static checks | No | Not run; this is a read-only decision task, not a code change. |
| **E2** stdlib/SQLite probes | Yes | Temporary SQLite databases under `/tmp`; no production DB; no repository writes. |
| **E3** focused pytest | No | Dependencies are not installed in this environment; tests are cited as coverage references, not as fresh passes. |
| **E4** full pytest | No | Same reason. |
| **E5** CI | No | No workflow triggered, per task restriction. |
| **E6** independent review | No | No separate reviewer identity. |
| **E7** owner acceptance | No | This report prepares decisions; it does not grant acceptance. |
| **E8** publication | No | No commit, push, PR, release, or deployment. |

**Important evidence limit:** the R-1 and R-2 probes deliberately insert rows with direct SQL to simulate corrupted or legacy data. Those inserts are **not** production write paths. The probes prove how the current code classifies such rows; they do not prove that production code can create them.

**Quality gates:** `python3 tools/check_quality_gates.py` returned `G1`–`G7` **PASS** with `GATES_EXIT=0`. The gate check is read-only and did not change the working tree.

---

## 3. R-1 — Conversation identity validation across lifecycle states

### 3.1 The four identities are not the same thing

| Identity | Where it lives | Current role |
| --- | --- | --- |
| **Ownership identity** | `attachment_batches.telegram_id` | Owner isolation. Every owner-facing query takes `telegram_id`; cancellation and clearance also require it. |
| **Conversation identity** | `attachment_batches.conversation_id` | Canonical routing target for live, expired-pending, and terminal batches. |
| **Routing identity** | `awaiting_state` + `last_accessed_conversation` target set | The conversation(s) the incoming text can actually reach; also used by the send-time F-5 guard. |
| **Historical evidence identity** | `attachment_message_identity(telegram_id, chat_id, message_id, batch_id, conversation_id)` | Proves that a specific incoming Telegram message was associated with a batch. It is independent of `processed_updates` and is never deleted by the reaper. |

The current amendment does **not** require all four to have identical validation rules. Its rule 2 says reliable association is a non-blank `conversation_id` **and, for unresolved states only, identity rows agreeing with it** (`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:23-29`). That is the implemented policy this report evaluates.

### 3.2 Relevant code paths

| Path | Location | What it does |
| --- | --- | --- |
| Batch/item schema | `bot/db.py:1498-1551` | `attachment_batches` has `telegram_id`, `conversation_id`, `t0`, `status`; `attachment_message_identity` has its own `conversation_id`. There is no database `CHECK` or trigger requiring the two conversations to match. |
| Batch status sets | `bot/db.py:400-478` | Defines pending, intent_recorded, dispatching, uncertain, delivered, expired, rejected, failed, cancelled; unresolved, reapable, clearable, cancellable sets. |
| New batch creation | `bot/attachments.py:1116-1122`, `bot/attachments.py:1185-1195`, `bot/db.py:3525-3581` | Conversation is authorized first, then written into the batch. |
| Append to existing batch | `bot/db.py:3418-3523` | Re-checks owner, exact `conversation_id`, pending status, and deadline inside `BEGIN IMMEDIATE`. |
| Intent + identity write | `bot/handlers.py:3488-3499`, `bot/db.py:3250-3347` | `record_attachment_intent` requires `batch.conversation_id == conversation_id` (`bot/db.py:3302-3309`) and writes the identity row with that same `conversation_id` (`bot/db.py:3334-3339`). |
| Live query | `bot/db.py:2719-2745` | Owner-scoped `pending` batches; liveness by fixed `t0 + 15m`. |
| Expired-pending query | `bot/db.py:2760-2794` | Owner-scoped `pending` batches that are no longer live; scoped by target conversations. |
| Unresolved query + conflict validation | `bot/db.py:2796-2860` | `blocking_unresolved_attachment_batches` and `_unresolved_batch_blocks_targets`; missing/blank conversation or missing/conflicting identity rows fail closed owner-wide. |
| Terminal query | `bot/db.py:2897-2910` | Owner-scoped terminal rows; no identity check. |
| Owner listing | `bot/db.py:2912-2918`, `bot/handlers.py:3668-3690` | `/attachments` displays `batch.conversation_id` only; it does not display identity rows. |
| Routing classification | `bot/db.py:3113-3232` | Single decision point. Unresolved first; incoming message identity; live; expired-pending; terminal; cancelled; none. |
| Cancellation | `bot/db.py:2634-2716`, `bot/handlers.py:3740-3783` | Owner + explicit `batch_id`; no conversation check. |
| Clearance | `bot/db.py:2920-3001` | Owner + explicit `batch_id`; only `expired`/`rejected`; writes a settings marker, not a batch status. |
| Reaper | `bot/attachments.py:1336-1357`, `bot/attachments.py:1379-1505`, `bot/attachments.py:1577-1615` | Global terminal/expiry sweep; does not use `conversation_id` for ownership or routing. |
| Outbox + F-5 guard | `bot/db.py:5914-6211` | `BEGIN IMMEDIATE`; reclassifies attachment routing for `{conversation_id}` before writing the outbox row; rolls back on a blocking state. |

### 3.3 Observed behavior under identity conflict (E2 probe)

Probe setup: a temporary SQLite database; one batch with `conversation_id = A`; one identity row with `conversation_id = B`; classify for targets A, B, and C. This simulates corrupted or legacy data, not a normal write.

```text
case|batch_cid|identity_cid|target_A|target_B|target_C
pending/live|a|b|live|none|none
pending/expired|a|b|expired_pending|none|none
intent_recorded|a|b|unresolved|unresolved|unresolved
dispatching|a|b|unresolved|unresolved|unresolved
uncertain|a|b|unresolved|unresolved|unresolved
expired|a|b|terminal_unproven|none|none
rejected|a|b|terminal_unproven|none|none
delivered|a|b|terminal_unproven|none|none
failed|a|b|terminal_unproven|none|none
cancelled|a|b|cancelled|cancelled|cancelled
```

Missing identity and blank conversation controls:

```text
missing_identity|batch_cid|target_A|target_B|target_C
pending|a|live|none|none
pending|a|expired_pending|none|none
intent_recorded|a|unresolved|unresolved|unresolved
expired|a|terminal_unproven|none|none
rejected|a|terminal_unproven|none|none

blank_conversation|status|target_B
pending|blank|live
intent_recorded|blank|unresolved
expired|blank|terminal_unproven
rejected|blank|terminal_unproven
```

**Directly observed facts:**

1. For **unresolved** states, a conflicting or missing identity row blocks **all** targets (owner-wide), because `_unresolved_batch_blocks_targets` returns `True` when the identity conversation set does not equal the batch conversation (`bot/db.py:2847-2860`).
2. For **live** and **terminal** states, a conflicting identity row does **not** block the identity conversation B. The batch is scoped only by `batch.conversation_id = A` (`bot/db.py:3186-3209`). Target B classifies `NONE`.
3. A **blank** batch conversation fails closed owner-wide for live, expired, and terminal states because `_conversation_in_scope` returns `True` for a blank/non-string conversation (`bot/db.py:2747-2758`).
4. A **missing** identity row is normal for a live `pending` batch before accompanying text, and for a terminal batch that never recorded intent. It is not treated as a conflict for live/terminal; terminal missing identity is handled by `TERMINAL_UNPROVEN` in the batch's own conversation.
5. `cancelled` is non-blocking by design and ignores the identity conflict.

### 3.4 Impact analysis

| Question | Finding | Evidence |
| --- | --- | --- |
| **1. Cross-conversation blocking** | Under a conflict, the current code **under-blocks** the identity conversation B for live/terminal states; it does not over-block unrelated C. Unresolved states still fail closed owner-wide. | Probe table; `bot/db.py:3186-3209`; `bot/db.py:2847-2860`. |
| **2. Cross-conversation access** | No attachment content is read through `conversation_id`. Staging access is by owner + `batch_id` + opaque token; `_store_prepare` validates the batch conversation format but does not read bytes by conversation. The effect is routing/blocking, not direct content access. | `bot/attachments.py:706-735`; `bot/attachments.py:1096-1207`. |
| **3. Incorrect cancellation** | No wrong-batch cancellation observed. Cancellation requires owner + explicit `batch_id`; another owner gets `not_found`; the owner can cancel their own batch by ID regardless of the displayed conversation. A conflict does not redirect the CAS to another batch. | `bot/db.py:2657-2680`; probe: `other_owner_cancel=not_found`, status stayed `pending`; `owner_cancel=cancelled`. |
| **4. Incorrect terminal-state reporting** | Yes, under a conflict. `/attachments` displays `batch.conversation_id = A`, while the identity evidence says B. Classification reports `terminal_unproven` for A and `none` for B. | `bot/db.py:2912-2918`; `bot/handlers.py:3683-3685`; probe: `owner_list_conversation=a`, `identity_conversation=b`. |
| **5. Incorrect audit attribution** | No conversation attribution defect observed in the cancellation audit: the audit value is `<owner>|<timestamp>|<from>->cancelled`, with no conversation field. Reaper logs batch id/status, not conversation. | `bot/db.py:2698-2707`; `bot/attachments.py:1605-1608`. |
| **6. Evidence association with the wrong conversation** | Yes, under a conflict: the batch row and `/attachments` say A; the durable identity row says B. The identity evidence is not deleted, but the association is split. This is the main data-integrity consequence. | `bot/db.py:1539-1549`; probe above. |
| **7. Other integrity/authorization defects** | No owner-isolation break observed. No cross-owner cancellation. No identity-row deletion by the reaper. The live/terminal under-block can allow a new prompt to B while a live/terminal batch is associated with B; the F-5 guard inherits the same scoping. | `bot/db.py:2410-2418`; `bot/db.py:3070-3103`; `bot/db.py:5997-6009`. |

### 3.5 Can production code create a conflict?

**Directly observed source facts:**

- `accept_attachment_item_into_new_batch` writes the authorized conversation into the batch (`bot/attachments.py:1116-1122`, `bot/attachments.py:1185-1195`, `bot/db.py:3561-3569`).
- `record_attachment_intent` re-reads the batch and requires `batch.conversation_id == conversation_id` before writing the identity row (`bot/db.py:3302-3309`); the identity row uses that same value (`bot/db.py:3334-3339`).
- A search across `bot/`, `automation/`, `tools/`, and `main.py` found **no** production `UPDATE attachment_batches SET conversation_id ...` and **no** production `UPDATE`/`DELETE` of `attachment_message_identity`.
- `create_attachment_batch` and `mark_attachment_batch_status` are public helpers but have **no production callers**; tests and direct DB access can create arbitrary states.
- The schema has no `CHECK` or trigger tying `attachment_message_identity.conversation_id` to `attachment_batches.conversation_id` (`bot/db.py:1505-1514`, `bot/db.py:1539-1549`).

**Inference:** a conflict requires direct DB mutation, corruption, a future code defect, or a legacy/imported row. It is **not** reachable through the current normal upload/text path. Therefore R-1 is **not a confirmed defect under current write invariants**; it is a **defense-in-depth gap** if corrupted data is considered in scope.

### 3.6 Alternatives

#### A. Validate identity consistency for every lifecycle state

- **Security/data integrity:** strongest if implemented correctly; closes the live/terminal under-block.
- **Compatibility with existing SQLite records:** no schema migration is needed for a read-only check, but existing conflict rows would start blocking.
- **Migration:** none required for validation; an audit/backfill is advisable before enabling.
- **Performance/locking:** one extra indexed query per batch (`idx_attachment_message_identity_batch`); owner-scoped lists are small. No write lock needed for classification.
- **Test coverage:** full matrix: every state × missing/matching/conflicting/multiple identity rows, plus normal live pending without identity.
- **Risk of blocking unrelated conversations:** **high** if "validate every state" treats a missing identity as a conflict. A normal live `pending` batch has no identity until accompanying text; requiring identity would fail closed owner-wide for ordinary uploads. A terminal `rejected` produced by Stage B validation may also have no identity. This alternative is too broad unless it explicitly distinguishes missing from conflicting.
- **Additional risk:** `delivered`/`failed` conflicts have no `/attachments_clear` path (`bot/db.py:466-470`), so a conflict could create a permanent block requiring operator intervention.

#### B. Validate unresolved and live states, with explicit historical handling for terminal records

- **Security/data integrity:** closes the live under-block and gives terminal records an explicit historical rule without pretending the identity row is routing authority.
- **Compatibility:** no schema migration; existing conflict rows may start blocking in the involved conversations.
- **Migration:** none required; a read-only audit is advisable.
- **Performance/locking:** one indexed identity query per live/terminal batch; no write lock.
- **Test coverage:** matrix for live (missing identity allowed; conflict blocked), unresolved (current), terminal (missing identity → `TERMINAL_UNPROVEN` in own conversation; conflict → involved conversations or operator resolution), plus F-5 guard and cancellation/reaper.
- **Risk of blocking unrelated conversations:** medium. Scope conflict to `{batch.conversation_id} ∪ identity_conversations`, not owner-wide, to avoid blocking C. For `delivered`/`failed`, define an operator recovery path before enabling, because there is no user clearance.
- **Interpretation:** this is the **narrower defense-in-depth option**. It is not the current amendment rule; it would require a separate owner decision.

#### C. Keep current behavior and document why it is safe

- **Security/data integrity:** normal writes atomically enforce equality; the only exposure is corrupted/legacy data. No new permanent blocks; no false positives for ordinary pending batches.
- **Compatibility:** none; existing rows behave exactly as today.
- **Migration:** none.
- **Performance/locking:** none.
- **Test coverage:** no new routing tests required; add a read-only integrity audit/monitoring test if owner wants detection.
- **Risk of blocking unrelated conversations:** none new. The residual risk is under-blocking under corruption, and the current docstrings overclaim fail-closed behavior for live/terminal conflicts.
- **Required correction:** `classify_attachment_routing` and `has_terminal_attachment_batch` docstrings say a conflicting identity fails closed owner-wide for terminal/live, but the code does not (`bot/db.py:2883-2885`, `bot/db.py:3133-3135`). The amendment rule 2 says only unresolved states use identity-row agreement (`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:25`). The docstrings should be corrected to match the implemented policy.

### 3.7 R-1 recommendation

**Recommendation: C now, with documentation correction and a read-only integrity audit; B only as a separately authorized future task.**

Reasoning:

1. The normal write path atomically enforces `batch.conversation_id == identity.conversation_id`; conflict is corruption-only.
2. Alternative A as stated would break ordinary live `pending` batches that have no identity yet, and could permanently block `delivered`/`failed` conflicts.
3. Alternative B is a reasonable defense-in-depth improvement, but it changes the current amendment policy, needs a recovery path for `delivered`/`failed`, and needs a full test matrix. It should not be bundled into release readiness.
4. C preserves current behavior, avoids new owner-wide blocking, and is consistent with the implemented amendment rule 2. It requires correcting the docstrings and optionally adding a read-only audit query.

**Classification:** **Acceptable existing behavior + documentation gap.** Not a confirmed defect under current write invariants. Defense-in-depth improvement B remains available.

**Read-only audit query (for owner/ops; not run here):**

```sql
SELECT b.telegram_id, b.batch_id, b.conversation_id, i.conversation_id
FROM attachment_batches b
JOIN attachment_message_identity i
  ON i.telegram_id = b.telegram_id AND i.batch_id = b.batch_id
WHERE i.conversation_id <> b.conversation_id
GROUP BY b.telegram_id, b.batch_id, b.conversation_id, i.conversation_id;
```

Also check blank batch conversations:

```sql
SELECT telegram_id, batch_id, status
FROM attachment_batches
WHERE conversation_id IS NULL OR TRIM(conversation_id) = '';
```

No production database was accessed in this task.

**Owner decision R-1:** **Yes.** Confirm C (keep current behavior + correct docs + audit), or authorize B as a separate future task with a defined recovery path for `delivered`/`failed` conflicts. The amendment record itself says formal owner approval is `UNVERIFIED` (`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:5-10`), so this decision should be explicit.

---

## 4. R-2 — Missing producer for batch state `rejected`

### 4.1 First, distinguish two different things

| Name | What it is | Produced today? |
| --- | --- | --- |
| `rejected` | A **batch lifecycle status** in `ATTACHMENT_BATCH_STATUSES` (`bot/db.py:418`, `bot/db.py:424-434`). | **No.** |
| `rejected_ineligible` | An **update processing outcome** in `processed_updates.outcome`, ack-eligible (`bot/update_outcomes.py:34`, `bot/update_outcomes.py:52-57`). | **Yes**, via `Database.record_rejected_ineligible` (`bot/db.py:3372-3398`). |

The previous lifecycle summary's omission was about the **batch status** `rejected`, not the update outcome. They must not be conflated.

### 4.2 Production producer scan

Search scope: `bot/`, `automation/`, `tools/`, `main.py`.

| State | Production producer | Evidence |
| --- | --- | --- |
| `pending` | New batch: `accept_attachment_item_into_new_batch`; append leaves parent `pending`. | `bot/attachments.py:1185-1195`; `bot/db.py:3525-3581`; `bot/db.py:3418-3523`. |
| `intent_recorded` | `record_attachment_intent`. | `bot/handlers.py:3490`; `bot/db.py:3250-3347`. |
| `expired` | `try_transition_attachment_batch_status` from expired pending acceptance and from the reaper. | `bot/attachments.py:1154-1159`; `bot/attachments.py:1587-1592`; `bot/db.py:2613-2632`. |
| `cancelled` | `cancel_pending_attachment_batch`. | `bot/attachments.py:1255`; `bot/db.py:2634-2716`; `bot/handlers.py:3740-3783`. |
| `dispatching` | **None.** | No production assignment; constants/status sets only. |
| `uncertain` | **None.** | No production assignment; constants/status sets only. |
| `delivered` | **None.** | No production assignment; constants/status sets only. |
| `rejected` | **None.** | No production assignment; constants/status sets only. |
| `failed` | **None.** | No production assignment; constants/status sets only. |

Additional observations:

- `mark_attachment_batch_status` can write any status but has **no production callers** (`bot/db.py:2601-2611`).
- `create_attachment_batch` can create any status but has **no production callers** (`bot/db.py:2378-2400`).
- `try_transition_attachment_batch_status` is generic but production callers use only `pending -> expired` (`bot/attachments.py:1154`, `bot/attachments.py:1587`).
- `rejected` appears in `ATTACHMENT_BATCH_REAPABLE_STATUSES` (`bot/db.py:439-445`) and `ATTACHMENT_BATCH_CLEARABLE_STATUSES` (`bot/db.py:466-470`), so it is wired for reaping and clearance even without a producer.
- Tests create `rejected` rows directly, e.g. `tests/test_ohb2_def001_reaper.py:166-178`, `tests/test_wp01_attachment_lifecycle.py:99-107`, `tests/test_wp01_stage1_cancellation.py:172-189`.

### 4.3 Lifecycle transition matrix

| State | How entered | Producer / transition | Reachable in production | Terminal | Blocks routing | Cancellable | Reaper-managed | Recovery path | Evidence retained |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `pending` | First file creates batch; later files append | `accept_attachment_item_into_new_batch` / `accept_attachment_item` | Yes | No | Yes (LIVE; expired → EXPIRED_PENDING) | Yes | Only after expiry (reaper marks `expired`) | Accompanying text, cancel, or expiry | Batch/item rows; identity only after intent |
| `intent_recorded` | Eligible accompanying text | `record_attachment_intent` | Yes | No | Yes (UNRESOLVED) | Yes (DEF-001 amendment) | No (skipped) | Cancel (audited); Stage B future | `intent_text` + identity row + item rows |
| `dispatching` | No producer | None | **No** | No | Yes (UNRESOLVED) | No | No (skipped) | None until Stage B | Constants only; direct DB/tests |
| `uncertain` | No producer | None | **No** | No | Yes (UNRESOLVED) | No | No (skipped) | None until Stage B | Constants only; direct DB/tests |
| `delivered` | No producer | None | **No** | Yes | Yes (TERMINAL) | No | Yes | None (no clearance) | Constants only; direct DB/tests |
| `expired` | Deadline; expired pending acceptance; reaper | `try_transition_attachment_batch_status` | Yes | Yes | Yes (EXPIRED_PENDING / TERMINAL) | No | Yes | `/attachments_clear` | Batch/item rows; identity retained |
| `rejected` | No producer | None | **No** | Yes | Yes (TERMINAL) | No | Yes | `/attachments_clear` | Constants; direct DB/tests; identity retained |
| `failed` | No producer | None | **No** | Yes | Yes (TERMINAL) | No | Yes | None (no clearance) | Constants only; direct DB/tests |
| `cancelled` | Explicit command | `cancel_pending_attachment_batch` | Yes | No | No (CANCELLED) | Already cancelled | No (non-reapable) | None needed | Batch/item/intent/identity retained; audit marker |

### 4.4 Specific questions

1. **Is `rejected` intentionally reserved for a future producer?**
   **Yes.** The staged implementation plan defines it in the Stage A0 state set (`docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:595-602`) and Stage B2 uses terminal outcomes including `rejected` (`docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:756-766`). The manual-transfer decision record explicitly says `dispatching`/`uncertain`/`delivered`/`rejected`/`failed` are **never written** (constants only) (`docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md:135-140`). The upload proposal defines `rejected` as a terminal validation/policy refusal (`docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md:1148-1157`).

2. **Is it currently reachable through any real production path?**
   **No.** No production assignment was found. Only constants, status sets, tests, and direct DB access create it.

3. **Could an unexpected transition leave a batch permanently stuck?**
   **Not for `rejected`.** If a `rejected` row exists, `/attachments_clear` accepts it (`bot/db.py:2920-3001`), and the reaper may clean terminal bytes (`bot/db.py:439-445`; `bot/attachments.py:1617-1660`). Probe: a `rejected` batch with identity conflict classified `terminal_unproven`, then `clear=cleared`, then `none`; status stayed `rejected` and the identity row remained. A blank `conversation_id` would make it owner-wide before clearance, but clearance is still available. `delivered`/`failed` have no clearance path, but they are separate states with no producer.

4. **Does the absence of a producer cause incorrect routing or data loss?**
   **No normal-path effect.** There is no normal path that creates `rejected`. If a row is created by direct DB/tests, it is terminal and blocks its own conversation (or owner-wide if `conversation_id` is blank) until cleared; under an identity conflict it currently blocks only `conversation_id`; it does not silently unblock or fall back to the prompt path. The reaper may delete terminal bytes by design; identity evidence remains. No data loss was observed beyond the documented terminal cleanup.

5. **Is a producer actually required, or is the state unnecessary?**
   **Not required for Stage A.** It is reserved for Stage B remote validation/rejection. The state is not unnecessary complexity: it is already wired into terminal routing, reaping, and clearance, and removing it would change the lifecycle contract. A producer should only be added in a separately authorized Stage B task with identity/ownership rules.

6. **Would removing or repurposing the state break historical compatibility?**
   **Yes.** `ATTACHMENT_BATCH_STATUSES` is the integrity whitelist used by `has_unknown_attachment_batch_status` (`bot/db.py:3003-3016`); removing `rejected` would make existing `rejected` rows "unknown" and trigger `AttachmentBatchIntegrityError` in classification. Reaper and clearance sets, tests, and Stage B design also depend on it. Removal would require a migration/backfill and an explicit compatibility plan. Not recommended.

### 4.5 Alternatives

#### A. Keep `rejected` as a reserved lifecycle state and document it

- **Security/data integrity:** no change; terminal handling, reaping, and clearance remain available.
- **Compatibility:** preserves existing rows and Stage B design.
- **Migration:** none.
- **Performance/locking:** none.
- **Test coverage:** add a lifecycle matrix test asserting no production producer; keep direct-DB tests for terminal/reaper/clearance behavior.
- **Risk:** the state remains unused until Stage B; documentation must be explicit so future readers do not assume a producer exists.

#### B. Implement a producer in a separately authorized task

- **Security/data integrity:** must define when a remote validation/policy rejection becomes terminal, and how identity/ownership are preserved.
- **Compatibility:** new writes to an existing state; no schema change needed.
- **Migration:** none, unless additional reason/evidence columns are required.
- **Performance/locking:** new transition must be atomic and idempotent; avoid blind retries.
- **Test coverage:** producer transition, duplicate update, identity consistency, reaper/clearance, crash windows.
- **Risk:** Stage B is **not authorized**; implementing now would expand scope and could create new terminal blocks without a completed remote contract.

#### C. Remove or redesign the state

- **Security/data integrity:** could simplify the state set, but requires deciding how existing `rejected` rows and Stage B validation are represented.
- **Compatibility:** breaks existing rows, tests, reaper/clearance sets, and Stage B plan; requires migration.
- **Migration:** required.
- **Performance/locking:** migration/locking cost.
- **Test coverage:** full migration and compatibility tests.
- **Risk:** high; no benefit for Stage A.

### 4.6 R-2 recommendation

**Recommendation: A — keep `rejected` reserved, document it, and do not create a producer now.**

**Classification:** **Intentional reserved state + documentation gap.** Not a confirmed defect. The absence of a producer is expected for Stage A; the previous lifecycle summary omitted the distinction and should be corrected.

**Owner decision R-2:** **Yes.** Confirm that `rejected` remains reserved for Stage B and that no producer is authorized before Stage B. If the owner instead wants to remove/repurpose it, require a separate migration/compatibility task.

---

## 5. F-5 — Telegram notification behavior after rejection

### 5.1 Exact rejection path

1. **Initial text handling.** `handle_text` first calls `_handle_accompanying_text` (`bot/handlers.py:3574-3584`).
2. **Early classification.** `_handle_accompanying_text` calls `classify_attachment_routing` (`bot/handlers.py:3401-3410`). If the state is `NONE`, it returns `False` and the normal prompt path continues (`bot/handlers.py:3413-3416`).
3. **Normal prompt path.** `handle_text` chooses the target and calls `_send_prompt` (`bot/handlers.py:3626-3663`).
4. **Pre-send unresolved check.** `_send_prompt` calls `blocking_unresolved_attachment_batches` before the outbox (`bot/handlers.py:3811-3825`).
5. **Deleted-target check.** `_is_deleted_with_retry` runs before the outbox transaction (`bot/handlers.py:3833-3848`). This is the race window that F-5 closes.
6. **Atomic acceptance guard.** `add_or_group_outbox` starts `BEGIN IMMEDIATE` (`bot/db.py:5982`), reclassifies routing for `{conversation_id}` (`bot/db.py:5991-6003`), and on a blocking state rolls back and raises `AttachmentStateChangedAtAcceptance` (`bot/db.py:6004-6009`). The outer handler also rolls back (`bot/db.py:6208-6210`).
7. **F-5 catch.** `_send_prompt` catches the exception and calls `_reject_accompanying_text` (`bot/handlers.py:3873-3881`).
8. **Durable rejection.** `_reject_accompanying_text` calls `db.record_rejected_ineligible` first (`bot/handlers.py:3548-3555`). That method commits `rejected_ineligible` in `processed_updates` inside `BEGIN IMMEDIATE` (`bot/db.py:3372-3398`). It does not write an outbox row, a batch row, or a user-state row.
9. **Telegram reply.** After the durable rejection, `_reject_accompanying_text` calls `await update.message.reply_text(reply)` (`bot/handlers.py:3556-3557`). A reply failure is caught and logged; the rejection remains durable (`bot/handlers.py:3558-3562`).
10. **No prompt dispatch.** The F-5 path returns before the outbox ack/wake (`bot/handlers.py:3880-3881`), so the original prompt is not dispatched.

### 5.2 What is guaranteed, and what is not

| Guarantee | Current F-5 behavior | Evidence |
| --- | --- | --- |
| **No prompt dispatch** | Yes. The handler returns before ack/wake. | `bot/handlers.py:3873-3881`; F-5 tests assert `client.sends == []`. |
| **No outbox record for the prompt** | Yes. The guard rolls back before insertion. | Probe: `outbox_count=0`; `bot/db.py:6004-6009`. |
| **No Telegram API call whatsoever** | **No.** `_reject_accompanying_text` calls `reply_text`. | `bot/handlers.py:3556-3557`. |
| **No user-visible notification** | **No.** The user receives the rejection text. | `ATTACHMENT_TEXT_UNRESOLVED_TEXT` (`bot/handlers.py:2846-2849`). |
| **Durable rejection outcome** | Yes, `rejected_ineligible` is committed before the reply. | `bot/db.py:3372-3398`; `bot/update_outcomes.py:34`. |
| **No awaiting-state consumption** | Yes. The guard runs before `consume_awaiting`; rollback preserves the row. | Probe: `awaiting_before_kind=reply`, `awaiting_after_kind=reply`; `bot/db.py:5991-6019`. |
| **No attachment lifecycle mutation** | Yes. The batch stays `pending`; no cancel/delete. | Probe: `batch_status=pending`; `bot/db.py:6004-6009`. |
| **No original prompt in the reply** | Yes. The reply is a fixed rejection constant, not the prompt text. | `bot/handlers.py:3877-3880`, `bot/handlers.py:2846-2849`. |
| **Retryable notification** | **No.** It is a direct best-effort `reply_text`, not an outbox item. | `bot/handlers.py:3534-3562`. |
| **Exactly-once notification** | **No.** D-30 explicitly forbids this claim. | `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1469-1479`. |

E2 probe output for the transaction boundary:

```text
raised AttachmentStateChangedAtAcceptance live
awaiting_before_kind= reply awaiting_after_kind= reply
awaiting_after_cid_matches= True
outbox_count= 0
batch_status= pending
update_outcome= None
```

The `update_outcome=None` is expected: the guard rolls back before the rejection outcome is written; `_reject_accompanying_text` writes `rejected_ineligible` afterward in a separate transaction.

### 5.3 Retry, duplicate, and failure behavior

- **Synchronous or outbox?** Synchronous direct `reply_text` inside the handler, not the outbox. It is not persisted as a notification intent.
- **Can it be retried?** No. If the reply fails, the exception is caught and logged; the rejection outcome remains. A Telegram redelivery is stopped by the durable `rejected_ineligible` outcome at the read-only dedupe barrier (`bot/handlers.py:814-867`; `bot/app.py:148`). The notification itself is not retried.
- **Can it fail independently?** Yes. A Telegram failure after the rejection commit does not undo the rejection. The user may receive no notice.
- **Can it produce duplicate notifications?** At function level, each `_reject_accompanying_text` invocation calls `reply_text` once. Normal redelivery after the rejection commit is skipped by `dedupe_update`. Two concurrent deliveries that both pass the read-only dedupe before either commits could each send a notice; this is an **inference from source**, not reproduced end-to-end. There is no notification-level idempotency key. This is consistent with D-30's explicit "no exactly-once" rule.
- **Can it be sent after the DB transaction rolled back?** Yes. The outbox transaction rolls back, then `record_rejected_ineligible` commits a new transaction, then the reply is sent. The reply is after rollback and after durable rejection.
- **Can it accidentally include or dispatch the original prompt?** No. The reply is a fixed rejection string; the original `text` is not passed to `_reject_accompanying_text`.
- **Can it alter awaiting or attachment lifecycle state?** No. It writes `processed_updates` (and, on failure, failure telemetry), not `user_state` or `attachment_batches`.

### 5.4 Alternatives

#### A. Keep the rejection notification

- **User experience:** user learns why the prompt was rejected; matches D-30 C1.
- **Operational observability:** direct Telegram failure is logged; no durable delivery guarantee.
- **Retry/duplicates:** no retry; normally one notice; concurrent duplicate delivery can duplicate (inference); no exactly-once.
- **Data integrity:** durable rejection first; no prompt/outbox; no awaiting/attachment mutation.
- **Additional state/outbox work:** none.
- **Exact guarantee:** durable rejection + best-effort zero-or-one notice per invocation; no prompt dispatch; no outbox row; no retry/exactly-once.

#### B. Suppress all Telegram API calls for this rejection path

- **User experience:** silent rejection; user may resend and be rejected again until the batch state changes.
- **Operational observability:** only the durable outcome/log; no user-facing signal.
- **Retry/duplicates:** no notification; no duplicate.
- **Data integrity:** same durable rejection; no prompt/outbox.
- **Additional state/outbox work:** none, but tests/policy must enforce no `reply_text`.
- **Exact guarantee:** **no Telegram API call at all**; durable rejection only; no user notice.

#### C. Record a durable notification intent for later delivery, without dispatching the original prompt

- **User experience:** eventual notice; may be delayed.
- **Operational observability:** durable, retryable, observable.
- **Retry/duplicates:** retries possible; duplicate delivery possible; no exactly-once.
- **Data integrity:** requires a separate notification kind/state; must not reuse the prompt outbox in a way that could dispatch the prompt.
- **Additional state/outbox work:** yes — new state/outbox/worker or an equivalent durable notification mechanism; this is the D-30 C2 option that was explicitly deferred (`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1466-1479`).
- **Exact guarantee:** durable notification intent + eventual best-effort delivery; no prompt; no exactly-once.

#### D. Another explicit, auditable notification policy

- **User experience/operational behavior:** depends on the policy (e.g., audit-only, coalesced notice, operator alert).
- **Retry/duplicates:** must be defined by the policy; no exactly-once by default.
- **Data integrity:** must not dispatch the prompt or mutate attachment state.
- **Additional state/outbox work:** depends; likely new policy/state.
- **Exact guarantee:** only what the policy explicitly states.

### 5.5 F-5 recommendation

**Recommendation: A — keep the single best-effort rejection notification.**

This is already the owner-approved D-30 policy: `rejected_ineligible` is durable and ack-eligible; the rejection reply is **one best-effort Telegram attempt**; exactly-once and guaranteed delivery are explicitly not claimed (`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1469-1479`). Option C is the deferred D-30 C2 durable-reply design and requires separate authorization. Option B is only appropriate if the owner now adopts a hard "zero Telegram API calls" policy, which would supersede D-30.

**Classification:** **Owner-approved policy under D-30; not a defect.**

**Owner decision F-5:** **No for A** (already approved policy). **Yes only if changing** to B (zero Telegram API calls), C (durable notification intent), or D (different policy).

---

## 6. Cross-cutting lifecycle and safety review

| Interaction | Finding |
| --- | --- |
| **R-1 stricter validation vs R-2 lifecycle transitions** | R-2 `rejected` has no producer. If a future Stage B producer writes `rejected` before identity exists, a broad R-1 rule that treats missing identity as a conflict would fail closed owner-wide and break legitimate rejections. Any R-1 B implementation must distinguish missing from conflicting identity. |
| **Could `rejected` block/unblock routing incorrectly?** | `rejected` is terminal and blocks its own conversation; `/attachments_clear` can clear it. No normal producer exists. If a future producer writes it, the producer must preserve `conversation_id` and identity consistency. |
| **Could F-5 notification behavior cause an unsafe retry?** | No. The rejection is durable before the reply; no prompt/outbox; no attachment/awaiting mutation. The reply is best-effort and not retried. A user retry may be rejected again by the still-present batch, which is fail-closed. |
| **Could any proposed fix erase attachment evidence?** | Not if R-1 remains read-only. The reaper never deletes `attachment_message_identity` (`bot/db.py:3070-3103`); it deletes terminal bytes only. F-5 does not touch attachments. R-2 producer work must preserve identity/intent/bytes. |
| **Could any proposal reintroduce owner-wide blocking?** | Alternative A (if missing identity is treated as conflict) could. Alternative B must scope conflicts to the involved conversations, not all owner conversations. C adds no blocking. Unresolved states already block owner-wide when association is unreliable; that is existing policy. |
| **Could any proposal create a false exactly-once claim?** | F-5 A/B/C must not claim exactly-once; D-30 already forbids it. R-2 producer/reaper must not claim exactly-once. R-1 is routing only and makes no delivery claim. |
| **R-1 conflict and the F-5 guard** | The F-5 guard calls `classify_attachment_routing` with `{conversation_id}` (`bot/db.py:5997-6003`). It inherits R-1's live/terminal scoping: a conflict in batch A with identity B does not block target B. If owner chooses R-1 B, the F-5 guard must be updated in the same authorized task and tested. |
| **R-2 and F-5** | A `rejected` batch is terminal; an F-5 rejection notification can be sent while a rejected batch exists, but the prompt is not dispatched. The user can clear `rejected` via `/attachments_clear`; no automatic fallback. |

**No proposal in this report introduces a new worker, scheduler, database owner, remote call, or Stage B implementation.**

---

## 7. Existing Stage B limitations (separate from R-1/R-2/F-5)

These are recorded separately and are **not** fixed by this report:

- `dispatching`, `uncertain`, `delivered`, `failed`, and `rejected` have **no producer** in current production code.
- `dispatching`/`uncertain` are unresolved and block; they have **no recovery path** until Stage B reconciliation (`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:42-44`).
- `delivered`/`failed` are terminal, block their own conversation, and have **no `/attachments_clear` path** (`bot/db.py:466-470`); they have no producer today.
- `rejected` is terminal and clearable; it has no producer today.
- Stage B1/B2/B3/C1 (remote upload, reconciliation, delivery, delivery evidence) remain **not authorized** (`docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:739-792`).
- No remote upload, reconciliation, delivery, or exactly-once claim is made by this report.

---

## 8. Evidence references

### 8.1 Source

- `bot/db.py:400-478` — batch statuses and unresolved/reapable/clearable/cancellable sets.
- `bot/db.py:1181-1196` — `AttachmentBatch` model.
- `bot/db.py:1498-1551` — attachment batch/item/identity schema.
- `bot/db.py:2378-2400` — `create_attachment_batch` (no production caller).
- `bot/db.py:2585-2599` — latest pending batch by owner+conversation.
- `bot/db.py:2601-2632` — status update and CAS transition.
- `bot/db.py:2634-2716` — cancellation, ownership, CAS, audit marker.
- `bot/db.py:2719-2794` — live and expired-pending owner queries.
- `bot/db.py:2796-2860` — unresolved query and identity-conflict validation.
- `bot/db.py:2862-2918` — cancelled/terminal/owner listings.
- `bot/db.py:2920-3001` — terminal clearance.
- `bot/db.py:3003-3016` — unknown-status integrity guard.
- `bot/db.py:3070-3103` — item reaping CAS; identity untouched.
- `bot/db.py:3113-3232` — `classify_attachment_routing`.
- `bot/db.py:3250-3347` — `record_attachment_intent`.
- `bot/db.py:3372-3398` — `record_rejected_ineligible` (update outcome, not batch status).
- `bot/db.py:3418-3523` — append to existing batch.
- `bot/db.py:3525-3581` — new batch creation.
- `bot/db.py:5914-6211` — outbox transaction and F-5 guard.
- `bot/handlers.py:94-100` — private-chat/user authorization.
- `bot/handlers.py:659-672` — `_guard`.
- `bot/handlers.py:814-867` — read-only dedupe barrier.
- `bot/handlers.py:903-910` — `_update_id`.
- `bot/handlers.py:2836-2849` — rejection text constants.
- `bot/handlers.py:3340-3357` — text target set.
- `bot/handlers.py:3360-3531` — `_handle_accompanying_text`.
- `bot/handlers.py:3534-3562` — `_reject_accompanying_text`.
- `bot/handlers.py:3574-3665` — `handle_text`.
- `bot/handlers.py:3668-3690` — `/attachments` listing.
- `bot/handlers.py:3740-3783` — `/attachments_cancel`.
- `bot/handlers.py:3786-3929` — `_send_prompt` and F-5 catch.
- `bot/attachments.py:477-500` — incoming file classification.
- `bot/attachments.py:706-735` — store prepare; owner/batch/conversation checks.
- `bot/attachments.py:1096-1207` — accept path.
- `bot/attachments.py:1240-1257` — cancellation service.
- `bot/attachments.py:1336-1357` — reaper terminal/non-reapable sets.
- `bot/attachments.py:1379-1505` — reaper sweep.
- `bot/attachments.py:1577-1615` — expired marking.
- `bot/attachments.py:1617-1660` — terminal batch planning.
- `bot/files.py:71-73` — conversation ID syntax validator.
- `bot/files.py:226-262` — conversation authorization/deletion checks.
- `bot/update_outcomes.py:28-57` — `rejected_ineligible` is an ack-eligible update outcome.
- `bot/app.py:148` — dedupe handler in group `-1`.

### 8.2 Decision and design records

- `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:5-10` — formal approval `UNVERIFIED`; technical decision implemented/reviewed.
- `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:23-29` — reliable association rule; only unresolved states use identity-row agreement.
- `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:31-44` — per-state table and remaining limitations.
- `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1450-1479` — D-30: durable `rejected_ineligible`, one best-effort rejection reply, no exactly-once, deferred durable reply.
- `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1544-1597` — D-32 state policy.
- `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1700-1748` — D-34 terminal fail-closed policy; policy only; no implementation authorization.
- `docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md:135-140` — defined-but-unused states; `dispatching`/`uncertain`/`delivered`/`rejected`/`failed` never written.
- `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:595-602` — Stage A0 state set includes `rejected`.
- `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:739-766` — Stage B1/B2, including terminal `rejected`.
- `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:785-792` — Stage C1 `delivered` evidence.
- `docs/proposals/OH-P0-SECURE-CONVERSATION-ATTACHMENT-UPLOAD-API.md:1148-1157` — remote state model; `rejected` is terminal validation/policy refusal.

### 8.3 Existing tests (coverage references, not fresh executions)

- `tests/test_ohb2_def001_f5_acceptance_race.py` — F-5 guard: no outbox, no prompt, rejection reply; other-conversation and cancelled controls.
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py` — unresolved conversation scoping, missing/conflicting identity, owner scoping.
- `tests/test_ohb2_def001_reaper.py:166-178` — terminal states including `rejected` are reaped.
- `tests/test_wp01_attachment_lifecycle.py:99-115` — `rejected`/`expired` clearance succeeds; `delivered`/`failed` clearance is rejected.
- `tests/test_wp01_stage1_cancellation.py:172-189` — `rejected` and other ineligible states are not cancellable.
- `tests/test_attachment_batch_schema.py:60-78` — status set includes `rejected`.
- `tests/test_attachment_batch_state_routing_f1_1a.py` — terminal routing and identity behavior (historical F1-1a coverage).
- `tests/test_attachment_terminal_routing_remediation.py` — terminal routing remediation.

No pytest, CI, or live Telegram test was run for this report. The test files are cited to show existing coverage, not to claim a fresh pass.

---

## 9. Explicit owner decisions required

| ID | Decision | Recommended answer | Why it matters |
| --- | --- | --- | --- |
| **OD-R1** | Should R-1 keep current behavior (C), or authorize narrower defense-in-depth validation (B)? | **C now**; B only as a separate task with recovery for `delivered`/`failed` conflicts | Current behavior is consistent with amendment rule 2; B changes policy and needs tests/recovery. |
| **OD-R1-DOC** | Approve correcting the `classify_attachment_routing` / `has_terminal_attachment_batch` docstrings that overclaim live/terminal identity-conflict fail-closed behavior? | **Yes** | The code and amendment say only unresolved states use identity-row agreement. |
| **OD-R1-AUDIT** | Approve a read-only integrity audit on the real database for conflicting/blank batch conversations? | **Yes, by owner/ops**; no production DB access by this agent | Detects corruption/legacy rows without changing routing. |
| **OD-R2** | Confirm `rejected` remains reserved for Stage B and no producer is authorized now? | **Yes** | Avoids unauthorized Stage B work and preserves compatibility. |
| **OD-R2-DOC** | Approve documenting `rejected` as defined-but-unused in the lifecycle documentation? | **Yes** | Corrects the prior lifecycle summary omission. |
| **OD-F5** | Keep the single best-effort rejection notification (A), or change to B/C/D? | **A** | A is already D-30 owner-approved policy; B is a new zero-API-call policy; C is the deferred D-30 C2 design. |
| **OD-STAGE-B** | Is Stage B (remote upload/reconciliation/delivery) authorized? | **No** | Current task and prior records keep Stage B blocked; no remote calls. |
| **OD-E5/E6/E7/E8** | Commit/push/PR, independent review, owner acceptance, release? | **Not authorized here** | This task is read-only decision preparation. |

---

## 10. Recommended implementation sequence for future authorized work

This sequence is a recommendation only; none of it is authorized by this report.

1. **Owner dispositions.** Record OD-R1, OD-R2, OD-F5, and OD-STAGE-B.
2. **Documentation-only correction (if approved).**
   - Correct the R-1 docstrings to match amendment rule 2: identity-row agreement is required for unresolved states; live/terminal use `conversation_id`, with blank conversation failing closed.
   - Add a lifecycle table entry that `rejected` is defined-but-unused until Stage B.
   - Do not change code or tests in this step.
3. **Read-only integrity audit (owner/ops).**
   - Run the conflict/blank queries in section 3.7 against a copy or read-only production access.
   - Record counts; do not mutate rows.
4. **If R-1 B is authorized (separate task).**
   - Write tests first: live missing identity allowed; live conflict blocked in involved conversations; terminal missing identity → `TERMINAL_UNPROVEN`; terminal conflict → involved conversations or operator resolution; `delivered`/`failed` conflict recovery; F-5 guard; cancellation/reaper.
   - Implement a read-only identity-consistency helper; no schema migration.
   - Scope conflict to `{conversation_id} ∪ identity_conversations`, not owner-wide.
   - Define an operator recovery path for `delivered`/`failed` conflicts before enabling.
   - Do not change `conversation_id` or identity rows.
5. **If R-2 producer is authorized (Stage B only).**
   - Define the remote validation/policy rejection condition.
   - Write the terminal transition atomically with identity/ownership checks.
   - Preserve `intent_text`, identity rows, and bytes; reaper/clearance behavior remains.
   - Add crash-window and duplicate-update tests.
6. **If F-5 changes (B/C/D).**
   - B: remove the `reply_text` call and update tests/policy; no new state.
   - C: design a durable notification intent separate from the prompt outbox; add retry/duplicate tests; do not claim exactly-once.
   - D: define the policy and its exact guarantee.
7. **Release gates remain unchanged.** E5 (commit/push/PR), E6 (independent review), E7 (owner acceptance), E8 (release) are separate and not satisfied by this report.

---

## 11. Decision matrix

| Finding | Classification | Evidence | Recommended option | Owner decision required? |
| --- | --- | --- | --- | --- |
| **R-1** | Acceptable existing behavior + documentation gap (not a confirmed defect) | E0: `bot/db.py:2847-2860`, `bot/db.py:3113-3232`, `bot/db.py:3302-3339`; E2: conflict matrix; amendment rule 2 (`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:23-29`) | **C** — keep behavior, correct docs, read-only audit; **B** only as separate authorized defense-in-depth | **Yes** (confirm C or authorize B) |
| **R-2** | Intentional reserved state + documentation gap | E0: producer scan; `bot/db.py:418`, `bot/db.py:439-470`; `docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md:135-140`; Stage B plan `:756-766`; E2: clear probe | **A** — keep reserved, document, no producer now | **Yes** (confirm reservation) |
| **F-5 notification** | Owner-approved policy under D-30; not a defect | E0: `bot/handlers.py:3534-3562`, `bot/handlers.py:3873-3881`, `bot/db.py:3372-3398`, `bot/db.py:5991-6009`; D-30 `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1469-1479`; E2: guard rollback probe | **A** — keep single best-effort rejection notice | **No for A**; **Yes only to change** to B/C/D |

**Cost of doing nothing / risk of recommended change:**

- **R-1 C:** cost = corruption-only under-block remains and docstrings mislead; risk of B = new blocking/permanent-block behavior for `delivered`/`failed` conflicts and policy change. C has no new blocking.
- **R-2 A:** cost = unused reserved state and future Stage B work; risk of B = unauthorized Stage B and new terminal blocks; risk of C = compatibility/migration break.
- **F-5 A:** cost = best-effort notice may be lost or duplicated; risk of B = silent rejection UX; risk of C = new durable notification state/worker and duplicate-delivery complexity. A is the existing D-30 policy.

---

## 12. Final Git baseline and change proof

Final state after creating this report (verified by read-only Git commands):

- Branch: `main`
- HEAD: `9c8b47569efac773bdcab4dccbf6baa332ee6cd9` (unchanged)
- Tree: `f9b224b7de1e2714ead5c134f4f1a342b120fbf6` (unchanged)
- Staged: `0`
- Modified tracked: `7` (same pre-existing files)
- Deleted: `0`
- Untracked: `6` (the original 5 plus this report)
- Ignored entries: `289`
- Tracked diff: `7 files changed, 477 insertions(+), 52 deletions(-)` (unchanged; this report is untracked)

**Exact changed-file list for this task:**

```text
docs/audits/OHB2-DEF001-OPEN-RISKS-DECISION-PACK.md   (new, untracked)
```

No other file was created, modified, deleted, renamed, staged, committed, or checked out by this task.

---

## 13. Notion tracker entry (prepared, not applied)

Notion was not modified. Availability check in this environment:

```text
NOTION_TOKEN=UNSET
NOTION_API_KEY=UNSET
NOTION_API_TOKEN=UNSET
NOTION_MCP_TOKEN=UNSET
notion_cli=ABSENT
builtin_mcp=ABSENT
```

Ready-to-copy entry, clearly marked **NOT APPLIED**:

```text
OHB2-DEF001 — Open Risks Decision Pack (NOT APPLIED)
Status: DONE (read-only preparation)
Report: docs/audits/OHB2-DEF001-OPEN-RISKS-DECISION-PACK.md
R-1: acceptable existing behavior + documentation gap; recommend C (keep + docs + read-only audit); owner decision required.
R-2: intentional reserved state + documentation gap; recommend A (keep reserved; no producer until Stage B); owner decision required.
F-5: owner-approved D-30 policy; recommend A (single best-effort rejection notice); owner decision only to change policy.
Release: NOT ESTABLISHED; E5/E6/E7/E8 outstanding.
No commit, push, PR, deployment, Telegram send, production DB access, or Notion write.
```

**NOT APPLIED.**

---

## 14. Confirmation

- **No application code or test code was modified.**
- **No existing documentation was modified.**
- **No Git state was changed:** no stage, commit, amend, stash, reset, clean, checkout, merge, rebase, tag, or push.
- **No remote state was changed:** no PR, deployment, CI trigger, or release.
- **No production database was accessed.**
- **No Telegram account was accessed and no Telegram message was sent.**
- **No Notion record was changed.**
- **Exactly one new report was created:** `docs/audits/OHB2-DEF001-OPEN-RISKS-DECISION-PACK.md`.

**Verdict: DONE (read-only decision preparation).** Release readiness remains **NOT ESTABLISHED / NOT RELEASED**; E5/E6/E7/E8 are still outstanding.
