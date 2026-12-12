# OHB2-DEF001 — Owner Decisions Implementation Record

- **Task ID:** `OHB2-DEF001-OWNER-DECISIONS-IMPLEMENTATION`
- **Date:** 2026-12-11
- **Type:** documentation-only implementation of selected owner decisions
- **Status:** documentation applied; no behavior change; Stage B not authorized

This record implements the owner selections supplied in the task brief. It does not implement Stage B, does not authorize production database access, and does not change the attachment lifecycle, Telegram handling, schema, or Mini App code.

---

## 1. Selected decisions

| Decision ID | Selected option | Implementation status |
| --- | --- | --- |
| **OD-R1** | **C:** Retain existing conversation-scoped behavior; do not broaden blocking to unrelated conversations; preserve identity-consistency safeguards and document their actual scope. | Documented |
| **OD-R1-DOC** | Approve the proposed docstring corrections. | Applied to `bot/db.py` |
| **OD-R1-AUDIT** | Authorize preparation of the read-only audit procedure, not unrestricted production execution. | Procedure documented; no production execution |
| **OD-R2** | **A:** Keep `rejected` reserved for a separately authorized Stage B implementation; no producer or transition change. | Documented |
| **OD-F5** | **A:** Retain D-30 best-effort rejection notification; no retries, durable notification intent, or exactly-once claim. | Documented; behavior unchanged |
| **OD-STAGE-B** | **NOT AUTHORIZED.** | No Stage B work performed |

---

## 2. OD-R1 / OD-R1-DOC — Conversation isolation documentation

### 2.1 Actual behavior retained

- Unresolved states (`intent_recorded`, `dispatching`, `uncertain`) use identity-row agreement:
  - Missing or conflicting identity evidence fails closed owner-wide.
  - Agreeing identity evidence scopes blocking to the batch's conversation.
- Live and terminal states use `attachment_batches.conversation_id`:
  - Identity-row conflict does not broaden blocking outside that conversation.
  - A blank/non-string `conversation_id` fails closed owner-wide.
- An incoming message whose identity maps to a batch returns `TERMINAL_ASSOCIATED` regardless of target conversation.
- No blocking was broadened to unrelated conversations for live/terminal batches or reliably associated unresolved batches; unreliable unresolved identity still fails closed owner-wide.

Source references: `bot/db.py:2847-2860`, `bot/db.py:3197-3236`, `bot/db.py:2747-2758`, `bot/db.py:3189-3195`.

### 2.2 Docstrings corrected

The exact replacements approved in `docs/audits/OHB2-DEF001-OWNER-DECISION-PREPARATION.md` §3.3 and §3.4 were applied to:

1. `Database.has_terminal_attachment_batch` in `bot/db.py` — now states it is a boolean existence check, does not inspect `conversation_id` or `attachment_message_identity`, and does not itself block.
2. `Database.classify_attachment_routing` in `bot/db.py` — now states items 2–5 use `conversation_id` only; identity-row agreement applies only to unresolved states; blank conversation fails closed owner-wide; a live/terminal identity conflict does not broaden blocking; incoming message identity remains a separate path.

These are documentation changes only. No executable statement, schema, transition, or query was changed.

---

## 3. OD-R1-AUDIT — Read-only audit procedure

### 3.1 Authorization boundary

- This procedure is **prepared**, not authorized for production execution by this task.
- A separate explicit owner/operator authorization is required before running it against any production database.
- This agent did not connect to, inspect, or execute anything against a production database.
- The procedure is strictly read-only: no `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, DDL, `VACUUM`, or transaction mutation.
- Do not use the results to auto-repair data. Any repair is a separate authorized task.

### 3.2 Prerequisites

- A read-only database file or snapshot, preferably a copy rather than the live production file.
- Filesystem permissions that grant **read access only** to the database file; do not grant write permission to the file, its directory, or its `-wal`/`-shm` companions.
- A read-only SQLite connection, such as URI `file:/path/to/snapshot.sqlite3?mode=ro` where applicable, or `sqlite3 -readonly`.
- `PRAGMA query_only=ON;` as an **additional** connection-level safeguard.
- `PRAGMA query_only` does **not** replace filesystem-level read-only permissions; use both.
- No execution against the live production database without separate owner/operator authorization.
- No `.env`, bot token, OpenHands key, or Telegram credentials are needed.
- Run off-peak if the attachment tables are large; the queries are read-only but may scan.
- Redact `telegram_id`, `chat_id`, `message_id`, and batch IDs from public reports; report aggregate counts or a controlled internal reference.

### 3.3 Safe execution wrapper

```sql
PRAGMA query_only=ON;
```

Then run only the `SELECT` statements below. Do not add `BEGIN`, `COMMIT`, `ROLLBACK`, DDL, or writes. A wrapper that opens `sqlite3 -readonly` is preferred.

### 3.4 Query catalog

| ID | Purpose | Expected output | Escalation |
| --- | --- | --- | --- |
| Q1 | Missing/blank batch conversation IDs | owner, batch, status, conversation | Any row: owner review; blank live/terminal is owner-wide fail-closed |
| Q1b | Missing/blank identity conversation IDs | owner, batch, chat, message, conversation | Any row: owner review |
| Q2 | Invalid batch conversation values | owner, batch, status, conversation | Any row: legacy/corruption review |
| Q2b | Invalid identity conversation values | owner, batch, chat, message, conversation | Any row: legacy/corruption review |
| Q3 | Orphan identity or owner mismatch | identity owner, batch, batch owner, identity/batch conversation | Any row: stop and escalate ownership integrity |
| Q4 | Identity conversation differs from batch conversation | owner, batch, identity/batch conversation | Any row: owner review; unresolved states fail closed owner-wide |
| Q5 | Multiple identity conversations per batch | owner, batch, distinct count, min/max conversation | Any row: owner review; preserve evidence |
| Q6 | Same chat/message maps to multiple owners/batches | chat, message, row/owner/batch counts | Any row: stop and escalate |
| Q7 | Unknown/unsupported batch status | owner, batch, status | Any row: integrity error; do not coerce |
| Q8a | `intent_recorded` without identity evidence | owner, batch, status | Any row: legacy/corruption review |
| Q8b | `intent_recorded` with blank intent text | owner, batch, status | Any row: integrity review; do not print text |
| Q8c | `pending` with identity rows | owner, batch, status, identity row count | Any row: legacy/corruption review |
| Q9 | Terminal clearance marker owned by another user | owner, batch, status, marker value | Any row: ownership integrity review |
| Q10 | Orphan attachment items (informational) | item, batch, status | Informational only; reaper intentionally supports orphans |

### 3.5 Exact SQL

#### Q1 — Missing/blank batch conversation IDs

```sql
SELECT telegram_id, batch_id, status, conversation_id
FROM attachment_batches
WHERE conversation_id IS NULL
   OR trim(conversation_id) = '';
```

#### Q1b — Missing/blank identity conversation IDs

```sql
SELECT telegram_id, batch_id, chat_id, message_id, conversation_id
FROM attachment_message_identity
WHERE conversation_id IS NULL
   OR trim(conversation_id) = '';
```

#### Q2 — Invalid batch conversation values

```sql
SELECT telegram_id, batch_id, status, conversation_id
FROM attachment_batches
WHERE typeof(conversation_id) <> 'text'
   OR length(conversation_id) > 64
   OR conversation_id GLOB '*[^A-Za-z0-9_-]*';
```

#### Q2b — Invalid identity conversation values

```sql
SELECT telegram_id, batch_id, chat_id, message_id, conversation_id
FROM attachment_message_identity
WHERE typeof(conversation_id) <> 'text'
   OR length(conversation_id) > 64
   OR conversation_id GLOB '*[^A-Za-z0-9_-]*';
```

#### Q3 — Identity rows orphaned or owned by a different user

```sql
SELECT i.telegram_id AS identity_owner,
       i.batch_id,
       b.telegram_id AS batch_owner,
       i.conversation_id AS identity_cid,
       b.conversation_id AS batch_cid
FROM attachment_message_identity i
LEFT JOIN attachment_batches b ON b.batch_id = i.batch_id
WHERE b.batch_id IS NULL
   OR b.telegram_id <> i.telegram_id;
```

#### Q4 — Identity conversation differs from batch conversation

```sql
SELECT i.telegram_id,
       i.batch_id,
       i.conversation_id AS identity_cid,
       b.conversation_id AS batch_cid
FROM attachment_message_identity i
JOIN attachment_batches b ON b.batch_id = i.batch_id
WHERE i.telegram_id = b.telegram_id
  AND i.conversation_id <> b.conversation_id;
```

#### Q5 — Multiple identity conversations for one batch

```sql
SELECT i.telegram_id,
       i.batch_id,
       COUNT(DISTINCT i.conversation_id) AS distinct_cids,
       MIN(i.conversation_id) AS min_cid,
       MAX(i.conversation_id) AS max_cid
FROM attachment_message_identity i
GROUP BY i.telegram_id, i.batch_id
HAVING COUNT(DISTINCT i.conversation_id) > 1;
```

#### Q6 — Duplicate/conflicting chat-message associations

```sql
SELECT chat_id,
       message_id,
       COUNT(*) AS rows,
       COUNT(DISTINCT telegram_id) AS owners,
       COUNT(DISTINCT batch_id) AS batches
FROM attachment_message_identity
GROUP BY chat_id, message_id
HAVING COUNT(DISTINCT telegram_id) > 1
    OR COUNT(DISTINCT batch_id) > 1;
```

#### Q7 — Unknown/unsupported batch status

```sql
SELECT telegram_id, batch_id, status
FROM attachment_batches
WHERE status IS NULL
   OR status NOT IN (
       'pending', 'intent_recorded', 'dispatching', 'uncertain',
       'delivered', 'expired', 'rejected', 'failed', 'cancelled'
   );
```

#### Q8a — `intent_recorded` without identity evidence

```sql
SELECT b.telegram_id, b.batch_id, b.status
FROM attachment_batches b
LEFT JOIN attachment_message_identity i
  ON i.telegram_id = b.telegram_id
 AND i.batch_id = b.batch_id
WHERE b.status = 'intent_recorded'
GROUP BY b.telegram_id, b.batch_id, b.status
HAVING COUNT(i.batch_id) = 0;
```

#### Q8b — `intent_recorded` with blank intent text

```sql
SELECT telegram_id, batch_id, status
FROM attachment_batches
WHERE status = 'intent_recorded'
  AND (intent_text IS NULL OR trim(intent_text) = '');
```

#### Q8c — `pending` with identity rows

```sql
SELECT b.telegram_id,
       b.batch_id,
       b.status,
       COUNT(i.batch_id) AS identity_rows
FROM attachment_batches b
JOIN attachment_message_identity i
  ON i.telegram_id = b.telegram_id
 AND i.batch_id = b.batch_id
WHERE b.status = 'pending'
GROUP BY b.telegram_id, b.batch_id, b.status;
```

#### Q9 — Terminal clearance marker owned by another user

```sql
SELECT b.telegram_id,
       b.batch_id,
       b.status,
       s.value AS clearance_value
FROM attachment_batches b
JOIN settings s
  ON s.key = 'attachment_terminal_clearance:' || b.batch_id
WHERE b.status IN ('expired', 'rejected')
  AND s.value <> CAST(b.telegram_id AS TEXT);
```

#### Q10 — Orphan attachment items (informational)

```sql
SELECT i.item_id, i.batch_id, i.status
FROM attachment_items i
LEFT JOIN attachment_batches b ON b.batch_id = i.batch_id
WHERE b.batch_id IS NULL;
```

### 3.6 Interpretation and escalation

- **Q3/Q6/Q7** — stop and escalate to the owner/security before any repair; these are ownership/integrity signals.
- **Q1/Q1b/Q2/Q2b/Q4/Q5/Q8a/Q8b/Q8c/Q9** — owner review; preserve rows and evidence; do not auto-fix.
- **Q10** — informational only; orphan items are intentionally supported by the reaper and must not be deleted blindly.
- Any unknown status is already a fail-closed integrity error in `classify_attachment_routing`; do not coerce it to `NONE`.
- Do not print `intent_text`, `display_name`, `staging_token`, or message content. The queries intentionally do not output them.

### 3.7 Read-only validation evidence

The exact SQL above was validated on a disposable temporary SQLite database only:

- All audit blocks start with `SELECT`.
- No `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, DDL, or transaction-control keyword is present.
- `PRAGMA query_only=ON` blocked a deliberate `CREATE TABLE` with `attempt to write a readonly database`.
- `total_changes` remained `0 -> 0` on the clean-schema run.
- No production database was accessed.

---

## 4. OD-R2 — `rejected` reserved-state contract

**Contract:**

> `"rejected" remains a reserved lifecycle state until a separately authorized Stage B implementation defines its producer and transitions.`

Facts recorded:

- No production path writes `attachment_batches.status = 'rejected'`.
- `rejected` is terminal, reapable, and clearable.
- Reaper cleanup deletes staged bytes only; it does not delete `attachment_message_identity`.
- `/attachments_clear` is the recovery path; it writes a settings marker and leaves the batch status `rejected`.
- Removing `rejected` from `ATTACHMENT_BATCH_STATUSES` would make historical rows “unknown” and trigger `AttachmentBatchIntegrityError`.
- `AcceptOutcome.REJECTED` (`bot/attachments.py`) and `rejected_ineligible` (`bot/update_outcomes.py`) are **not** batch statuses and are not producers for this state.

Documentation locations for future clarification (not changed by this task beyond this record):

- `bot/db.py:401-411` — status comment block.
- `docs/OPERATIONS_RUNBOOK.md:455-473` — attachment operations section.
- `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:31-40` — per-state table.
- `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:595-602`, `:756-766` — Stage A0/Stage B2 references.
- `docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md:135-140` — existing defined-but-unused statement.

Stage B remains **NOT AUTHORIZED**.

---

## 5. OD-F5 — Notification policy

Selected: **A — retain current D-30 best-effort rejection notification.**

Guarantees retained:

- Prompt is not dispatched.
- No prompt outbox row is created.
- Awaiting state remains unchanged.
- Attachment is not cancelled or deleted.
- One direct best-effort rejection notification is attempted.
- Delivery and exactly-once guarantees are **not** provided.
- No retries or durable notification intent are introduced.

D-30 reference: `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1469-1479`.

No notification code, Telegram handling, or outbox behavior was changed by this task.

---

## 6. Verification and change proof

Actual verification:

- `git diff --check` → exit `0`.
- `compile(bot/db.py)` → `compile=OK`.
- AST comparison of the current `bot/db.py` against the same file with only the two new docstrings reverted:
  `AST_EQUAL_WITHOUT_DOCSTRINGS=True`. This proves no executable AST changed by this task.
- `python3 tools/check_quality_gates.py` → `G1`–`G7` **PASS**, `GATES_EXIT=0`.

Changed files for this task:

```text
bot/db.py
docs/decisions/OHB2-DEF001-OWNER-DECISIONS-IMPLEMENTATION.md
```

`bot/db.py` changes are limited to the two approved docstrings. The other tracked modifications in the working tree pre-existed this task and were preserved.

Final Git state after this task:

- Branch: `main`
- HEAD: `9c8b47569efac773bdcab4dccbf6baa332ee6cd9` (unchanged)
- Tree: `f9b224b7de1e2714ead5c134f4f1a342b120fbf6` (unchanged)
- Staged: `0`
- Modified tracked: `7` (pre-existing)
- Deleted: `0`
- Untracked: `8` (pre-existing 7 plus this new record)
- Ignored: `289`

No commit, push, merge, PR, deployment, CI trigger, production database access, or Telegram call.

---

## 7. Notion tracker status

**NOT UPDATED.** Notion credentials and CLI are unavailable in this environment:

```text
NOTION_TOKEN=UNSET
NOTION_API_KEY=UNSET
NOTION_API_TOKEN=UNSET
NOTION_MCP_TOKEN=UNSET
notion_cli=ABSENT
```

Exact update text for the page/list named `قائمة`:

```text
OHB2-DEF001-OWNER-DECISIONS-IMPLEMENTATION — DONE (documentation-only)
Selected: OD-R1=C; OD-R1-DOC=approved; OD-R1-AUDIT=preparation authorized (no production execution); OD-R2=A; OD-F5=A; OD-STAGE-B=NOT AUTHORIZED.
Files changed: bot/db.py (two docstrings only); docs/decisions/OHB2-DEF001-OWNER-DECISIONS-IMPLEMENTATION.md (new).
Verification: git diff --check=0; compile=OK; AST_EQUAL_WITHOUT_DOCSTRINGS=True; quality gates G1-G7 PASS, exit 0.
No behavior/schema/lifecycle/Telegram/Mini App change. No commit/push/merge/PR/deploy/CI. No production DB or Telegram access.
Remaining: owner acceptance/release review; Stage B still not authorized.
```
