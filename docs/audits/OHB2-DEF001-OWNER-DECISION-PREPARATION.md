# OHB2-DEF001 — Owner Decision Preparation

- **Task ID:** `OHB2-DEF001-OWNER-DECISION-PREPARATION`
- **Date:** 2026-12-11
- **Mode:** read-only preparation for explicit owner decisions
- **Verdict:** **DONE** (all five decision areas prepared; no implementation)
- **Predecessor:** `docs/audits/OHB2-DEF001-OPEN-RISKS-DECISION-PACK.md`

This report prepares decisions. It does **not** approve any recommendation, change code, change tests, change documentation, execute a production audit, or authorize Stage B.

---

## 1. Baseline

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
?? docs/audits/OHB2-DEF001-OPEN-RISKS-DECISION-PACK.md
?? docs/audits/OHB2-DEF001-RELEASE-READINESS.md
?? tests/test_ohb2_def001_command_dispatch.py
?? tests/test_ohb2_def001_f5_acceptance_race.py
?? tests/test_ohb2_def001_handler_cancel.py
?? tests/test_ohb2_def001_reaper.py
```

Initial counts:

- Staged: `0`
- Modified tracked: `7`
- Deleted: `0`
- Untracked: `6`
- Ignored entries: `289`
- Tracked diff: `7 files changed, 477 insertions(+), 52 deletions(-)`

No branch switch, checkout, reset, stash, or clean was performed. All pre-existing work was preserved.

---

## 2. Method and evidence classes

| Evidence class | Used? | Notes |
| --- | --- | --- |
| **E0** source inspection | Yes | Exact file/function/line references below. |
| **E1** static checks | No | No code change; only quality gates at delivery. |
| **E2** stdlib/SQLite probes | Yes | Disposable SQLite databases under `/tmp`; no production DB. |
| **E3/E4** pytest | No | Not run; dependencies are not installed in this environment. Existing tests are cited as coverage references, not fresh passes. |
| **E5** CI | No | No workflow triggered. |
| **E6** independent review | No | No separate reviewer identity. |
| **E7** owner acceptance | No | All decisions remain `PENDING`. |
| **E8** publication | No | No commit, push, PR, release, or deployment. |

**Important:** the R-1 probes intentionally insert conflicting rows with direct SQL to simulate corruption/legacy data. That is **not** a production write path. The probes prove how current code classifies such rows; they do not prove production can create them.

---

## 3. OD-R1 — Proposed documentation correction

### 3.1 Exact current wording

#### A. `Database.has_terminal_attachment_batch` — `bot/db.py:2875-2889`

Current text (exact, lines 2879-2885):

```text
غرضها: تمييز «حالة نهائية» عن «مفيش أي دفعة» لأغراض التصنيف/التدقيق. **D-34 +
OHB2-DEF001-FINAL:** وجود دفعة نهائية **بيحجب نصّ محادثتها** (مش بيسقط لمسار
البرومت)، والتصنيف بيرجّع `TERMINAL_ASSOCIATED` (دليل هوية مُثبَت) أو
`TERMINAL_UNPROVEN` (بلا دليل هوية) **في المحادثات المستهدفة**؛ دفعة نهائية في
محادثة أخرى لنفس المالك لا تحجب نصًّا لمحادثة غير مرتبطة. الارتباط غير الموثوق
(محادثة فارغة/دليل هوية مفقود أو متعارض) يفشل مغلقًا على نطاق المالك. نطاق
**المالك** إلزامي (`telegram_id`) ⇒ عزل بين المستخدمين. قراءة فقط.
```

Problem: `has_terminal_attachment_batch` only runs:

```sql
SELECT 1 FROM attachment_batches
WHERE telegram_id=? AND status IN ('delivered','expired','rejected','failed')
LIMIT 1
```

It does **not** inspect `conversation_id`, `attachment_message_identity`, or clearance. It cannot itself block anything. The paragraph describes `classify_attachment_routing`, not this boolean helper. It also says missing/conflicting identity fails closed owner-wide for terminal records, which the implementation does not do.

#### B. `Database.classify_attachment_routing` — `bot/db.py:3122-3162`

Current text (exact, lines 3133-3135):

```text
**OHB2-DEF001-FINAL (يستبدل نطاق المالك في D-29/D-32/D-34-N2):** البنود 2–5 كمان
بتتقيّد بالمحادثات الهدف (`target_conversation_ids`) لما الارتباط موثوق؛ دليل هوية
الرسالة الواردة يفوز دائمًا (`TERMINAL_ASSOCIATED`) بغض النظر عن المحادثة.
```

Problem: “when the association is reliable” is not defined here. In the implementation, items 2–5 (live, expired-pending, terminal) use `attachment_batches.conversation_id` only. Identity-row agreement is checked only for unresolved states. The wording can be read as saying terminal/live identity conflicts are part of the reliability test; they are not.

### 3.2 Exact implemented behavior

| Case | Implemented behavior | Evidence |
| --- | --- | --- |
| Unresolved (`intent_recorded`/`dispatching`/`uncertain`), identity rows missing or conflicting | `_unresolved_batch_blocks_targets` returns `True`; blocks owner-wide | `bot/db.py:2847-2860` |
| Unresolved, identity rows agree with `conversation_id` | Blocks only when `conversation_id` is in the target set | `bot/db.py:2850-2860` |
| Live `pending` with conflicting identity | Scoped by `attachment_batches.conversation_id`; identity conflict does not broaden blocking | `bot/db.py:3186-3192` |
| Expired `pending` with conflicting identity | Scoped by `conversation_id`; identity conflict does not broaden blocking | `bot/db.py:3201-3204` |
| Terminal with conflicting identity | Scoped by `conversation_id`; identity conflict does not broaden blocking | `bot/db.py:3205-3225` |
| Live/terminal with blank/non-string `conversation_id` | `_conversation_in_scope` returns `True`; blocks owner-wide | `bot/db.py:2747-2758` |
| Incoming message identity maps to a batch | `TERMINAL_ASSOCIATED` regardless of target conversation | `bot/db.py:3178-3184` |
| Unknown/unsupported batch status | Raises `AttachmentBatchIntegrityError` before classification | `bot/db.py:3147-3167`, `bot/db.py:3003-3016` |

Fresh E2 probe on a disposable database (batch conversation A, identity conversation B; A/B/C are distinct conversation IDs):

```text
state|batch_cid|identity_cid|target_A|target_B|target_C
pending|A|B|live|none|none
pending (expired)|A|B|expired_pending|none|none
intent_recorded|A|B|unresolved|unresolved|unresolved
expired|A|B|terminal_unproven|none|none
rejected|A|B|terminal_unproven|none|none
delivered|A|B|terminal_unproven|none|none
failed|A|B|terminal_unproven|none|none
cancelled|A|B|cancelled|cancelled|cancelled

missing identity|state|target_A|target_B|target_C
missing|pending|live|none|none
missing|intent_recorded|unresolved|unresolved|unresolved
missing|expired|terminal_unproven|none|none
missing|rejected|terminal_unproven|none|none

blank conversation|state|target_A|target_B|target_C
blank|pending|live|live|live
blank|intent_recorded|unresolved|unresolved|unresolved
blank|expired|terminal_unproven|terminal_unproven|terminal_unproven
blank|rejected|terminal_unproven|terminal_unproven|terminal_unproven
```

This confirms the correction needed: only unresolved states use identity-row agreement; live/terminal use `conversation_id`; blank conversation is the owner-wide fail-closed case; incoming message identity is a separate historical-evidence path.

### 3.3 Proposed replacement — `has_terminal_attachment_batch`

Proposed docstring (exact replacement for the body of `bot/db.py:2876-2889`):

```python
        """هل فيه أي دفعة نهائية خام (delivered/expired/rejected/failed) للمالك؟

        قراءة فقط، بلا تصنيف وبلا فحص هوية. `True` هنا **لا يعني** أن نصًّا معيّنًا
        محجوب: `classify_attachment_routing` هو الذي يطبّق نطاق المحادثة والـclearance.
        هذه الدالة لا تفحص `conversation_id` ولا `attachment_message_identity`؛ لذلك
        لا يجوز تفسير `True` كـ«ارتباط غير موثوق» أو كحجب على نطاق المالك.

        - `conversation_id` الفارغ/غير النصّي: يفحصه `classify` عبر
          `_conversation_in_scope` ويفشل مغلقًا على نطاق المالك.
        - تعارض/غياب صفوف الهوية مقابل `conversation_id`: يفحصه `classify`
          للحالات غير المحسومة فقط عبر `_unresolved_batch_blocks_targets`؛
          الحالات live/terminal تُقيَّد بـ`attachment_batches.conversation_id`.
        - الصفوف التاريخية/التالفة: تُرصد ولا تُصحَّح هنا.

        **OHB2-WP01:** الدالة ترجّع وجود أي دفعة نهائية خام (حتى لو
        expired/rejected مُبرَّأة)؛ التصنيف هو اللي يطبّق استثناء الـclearance.
        """
```

Why this does not overstate:

- It states only what the function does: a boolean existence check.
- It explicitly says it does not inspect identity or conversation.
- It delegates blocking/clearance to `classify_attachment_routing`.
- It distinguishes unresolved identity validation from live/terminal conversation association.
- It leaves historical/corrupt rows unrepaired.

### 3.4 Proposed replacement — `classify_attachment_routing` lines 3133-3135

Proposed replacement (exact, for the three-line paragraph at `bot/db.py:3133-3135`):

```text
**OHB2-DEF001-FINAL (يستبدل نطاق المالك في D-29/D-32/D-34-N2):** البنود 2–5
بتتقيّد بالمحادثات الهدف (`target_conversation_ids`) باستخدام
`attachment_batches.conversation_id` فقط. **الحالات غير المحسومة (البند 1)**
هي الوحيدة التي تفحص تعارض/غياب صفوف `attachment_message_identity` مقابل
`conversation_id`: غياب/تعارض الدليل فيها يفشل مغلقًا على نطاق المالك.
الحالات live/terminal **لا** تفحص تعارض الهوية: `conversation_id` الفارغ/غير
النصّي يفشل مغلقًا على نطاق المالك، لكن تعارض صفوف الهوية مع `conversation_id`
لا يوسّع الحجب خارج `conversation_id` (سلوك مقصود بموجب تعديل DEF-001؛ راجع
`_conversation_in_scope`). دليل هوية الرسالة الواردة نفسه
(`message_identity_batch_id`) يفوز دائمًا (`TERMINAL_ASSOCIATED`) بغض النظر
عن المحادثة.
```

Why this does not overstate:

- It says items 2–5 use `conversation_id` only.
- It limits identity-row agreement to unresolved states.
- It states the exact blank-conversation fail-closed behavior.
- It says a conflicting identity does **not** broaden live/terminal blocking.
- It preserves the separate incoming-message identity rule.
- It does not claim historical/corrupt rows are repaired.

### 3.5 Tests that should protect the documented contract

Existing coverage to retain:

- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_missing_identity_evidence_fails_closed_owner_wide`
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_identity_pointing_to_other_conversation_fails_closed`
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_blank_conversation_id_fails_closed`
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_every_state_is_scoped_by_conversation`
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_live_pending_in_A_does_not_block_text_for_B`
- `tests/test_ohb2_def001_conversation_scoped_unresolved.py::test_terminal_in_A_does_not_block_text_for_B`
- `tests/test_attachment_message_identity_a3.py::test_terminal_with_identity_is_associated`
- `tests/test_attachment_message_identity_a3.py::test_terminal_without_identity_is_unproven`
- `tests/test_attachment_message_identity_a3.py::test_terminal_other_conversation_does_not_block_unrelated_text`
- `tests/test_attachment_terminal_routing_remediation.py` terminal-routing tests.

Tests that should be added in a separately authorized test/documentation task:

1. **Live identity conflict:** `pending` batch conversation A + identity conversation B; target A is `LIVE`, target B and C are `NONE`.
2. **Terminal identity conflict:** for `expired`, `rejected`, `delivered`, `failed`; target A is `TERMINAL_UNPROVEN`, targets B/C are `NONE` (unless B has incoming message identity, then `TERMINAL_ASSOCIATED`).
3. **Blank conversation owner-wide:** live/expired/terminal with blank `conversation_id`; all targets are blocked.
4. **Missing identity is not a conflict for live:** `pending` without identity remains `LIVE` in its conversation, `NONE` elsewhere.
5. **Missing identity terminal:** `expired`/`rejected` without identity is `TERMINAL_UNPROVEN` in its conversation, `NONE` elsewhere.
6. **Incoming message identity wins:** terminal batch with conflicting batch conversation but incoming message identity maps to it ⇒ `TERMINAL_ASSOCIATED` regardless target.
7. **`has_terminal_attachment_batch` is boolean-only:** with a conflicting identity row it returns `True`, and a direct assertion confirms it does not inspect identity/conversation (test the documented contract, not internals).
8. **Unknown status integrity:** existing `AttachmentBatchIntegrityError` tests remain.

These tests would lock the **current** documented contract under OD-R1 C. If the owner chooses B, tests must instead assert the narrower defense-in-depth behavior and its recovery path.

---

## 4. OD-R1-AUDIT — Read-only database audit

### 4.1 Safety rules for the operator

- Use a **read-only snapshot** or `sqlite3 -readonly`.
- Add `PRAGMA query_only=ON;` on the connection as defense in depth.
- Run only the `SELECT` statements below.
- Do not run `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, DDL, `VACUUM`, or transaction control.
- Do not paste actual `telegram_id`, `chat_id`, `message_id`, or batch IDs into public reports; report aggregate counts or redact identifiers.
- Treat every result as **corruption/legacy evidence**, not as an automatic repair instruction.
- Do not run these queries against production from this agent. This task did not access production.

### 4.2 Tables, columns, and indexes used

| Object | Columns used | Index support |
| --- | --- | --- |
| `attachment_batches` | `batch_id`, `telegram_id`, `conversation_id`, `status`, `intent_text` | PK `batch_id`; `idx_attachment_batches_owner(telegram_id, conversation_id)` |
| `attachment_message_identity` | `telegram_id`, `chat_id`, `message_id`, `batch_id`, `conversation_id`, `created_at` | PK `(telegram_id, chat_id, message_id)`; `idx_attachment_message_identity_batch(batch_id)` |
| `settings` | `key`, `value` | PK `key` |
| `attachment_items` | `item_id`, `batch_id`, `status` | PK `item_id`; `idx_attachment_items_batch(batch_id)` (optional orphan query) |

The attachment tables are expected to be small relative to the main conversation tables. Full scans are acceptable for an off-peak manual audit; all queries are read-only and do not take write locks beyond SQLite's normal read snapshot.

### 4.3 Audit queries

Each query is a single `SELECT` (no mutation). Query names are for operator reference.

#### Q1 — Missing/blank batch conversation IDs

```sql
SELECT telegram_id, batch_id, status, conversation_id
FROM attachment_batches
WHERE conversation_id IS NULL
   OR trim(conversation_id) = '';
```

- **Detects:** null/empty/whitespace-only `conversation_id`.
- **Tables/columns:** `attachment_batches(telegram_id,batch_id,status,conversation_id)`.
- **False positives:** none for current normal writes; whitespace-only is intentionally invalid.
- **Scan/index:** full scan; `trim()`/null predicates are not index-friendly.
- **Output:** owner, batch, status, conversation.
- **Interpretation:** corrupted/legacy row. For live/terminal, `classify` fails closed owner-wide; do not auto-delete.

#### Q1b — Missing/blank identity conversation IDs

```sql
SELECT telegram_id, batch_id, chat_id, message_id, conversation_id
FROM attachment_message_identity
WHERE conversation_id IS NULL
   OR trim(conversation_id) = '';
```

- **Detects:** null/empty identity conversation.
- **Tables/columns:** `attachment_message_identity(telegram_id,batch_id,chat_id,message_id,conversation_id)`.
- **False positives:** none expected.
- **Scan/index:** full scan; PK starts with `telegram_id`, not conversation.
- **Output:** owner, batch, chat, message, conversation.
- **Interpretation:** historical evidence is malformed; for unresolved states this fails closed owner-wide.

#### Q2 — Invalid batch conversation values

```sql
SELECT telegram_id, batch_id, status, conversation_id
FROM attachment_batches
WHERE typeof(conversation_id) <> 'text'
   OR length(conversation_id) > 64
   OR conversation_id GLOB '*[^A-Za-z0-9_-]*';
```

- **Detects:** non-text, over-64-character, or characters outside `[A-Za-z0-9_-]`.
- **Tables/columns:** `attachment_batches(telegram_id,batch_id,status,conversation_id)`.
- **False positives:** possible if the ID format changes in the future; currently it mirrors `bot/files.py:36` (`^[A-Za-z0-9_-]{1,64}$`). `typeof` can flag legacy non-text storage.
- **Scan/index:** full scan; `GLOB`/`length` are not index-friendly.
- **Output:** owner, batch, status, conversation.
- **Interpretation:** invalid ID; current production authorization rejects it, so this is legacy/corruption.

#### Q2b — Invalid identity conversation values

```sql
SELECT telegram_id, batch_id, chat_id, message_id, conversation_id
FROM attachment_message_identity
WHERE typeof(conversation_id) <> 'text'
   OR length(conversation_id) > 64
   OR conversation_id GLOB '*[^A-Za-z0-9_-]*';
```

- **Detects:** invalid identity conversation values.
- **Tables/columns:** `attachment_message_identity(telegram_id,batch_id,chat_id,message_id,conversation_id)`.
- **False positives:** future format changes; otherwise none.
- **Scan/index:** full scan.
- **Output:** owner, batch, chat, message, conversation.
- **Interpretation:** historical evidence malformed; inspect with Q4/Q5.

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

- **Detects:** identity row references a missing batch, or its owner differs from the batch owner.
- **Tables/columns:** identity owner/batch/conversation; batch owner/batch/conversation.
- **False positives:** orphan rows are blocked by the FK when `PRAGMA foreign_keys=ON`; if found, they are legacy/imported or foreign keys were disabled. Owner mismatch is not a normal path.
- **Scan/index:** identity scan; batch lookup via PK `batch_id`.
- **Output:** identity owner, batch, batch owner, identity conversation, batch conversation.
- **Interpretation:** ownership inconsistency; do not silently reassign. Resolve under an authorized data-repair task.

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

- **Detects:** same-owner identity/batch conversation mismatch.
- **Tables/columns:** identity owner/batch/conversation; batch conversation.
- **False positives:** none under current write invariant (`record_attachment_intent` requires equality); tests/direct DB can create them.
- **Scan/index:** identity scan; batch lookup via PK.
- **Output:** owner, batch, identity conversation, batch conversation.
- **Interpretation:** current live/terminal routing uses batch conversation; unresolved identity validation sees this as conflict. Treat as corruption/legacy; do not auto-rewrite.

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

- **Detects:** one batch has identity rows pointing at multiple conversations.
- **Tables/columns:** identity owner/batch/conversation.
- **False positives:** none expected; multiple messages in one batch should all use one conversation.
- **Scan/index:** identity PK/group temp B-tree; full identity scan.
- **Output:** owner, batch, distinct count, min/max conversation.
- **Interpretation:** internal evidence conflict; unresolved states fail closed owner-wide. Do not delete identity rows.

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

- **Detects:** the same Telegram chat/message maps to multiple owners or batches.
- **Tables/columns:** identity chat/message/owner/batch.
- **False positives:** none expected for private chats; if the bot is ever used with shared chats, review policy first. Current authorization requires private chats (`bot/handlers.py:94-100`).
- **Scan/index:** full identity scan; group temp B-tree.
- **Output:** chat, message, row count, owner count, batch count.
- **Interpretation:** historical identity conflict; preserve rows and investigate provenance.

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

- **Detects:** status outside `ATTACHMENT_BATCH_STATUSES`.
- **Tables/columns:** `attachment_batches(telegram_id,batch_id,status)`.
- **False positives:** a future status introduced before this query is updated; that is still an integrity event for the current code.
- **Scan/index:** full scan.
- **Output:** owner, batch, status.
- **Interpretation:** `classify` raises `AttachmentBatchIntegrityError`; do not coerce to `NONE`.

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

- **Detects:** unresolved intent state without the identity row that production writes atomically.
- **Tables/columns:** batch owner/batch/status; identity batch.
- **False positives:** tests/direct DB may create this; normal production should not.
- **Scan/index:** batch owner index + identity PK lookup; group temp B-tree.
- **Output:** owner, batch, status.
- **Interpretation:** legacy/corruption; unresolved state currently fails closed owner-wide when identity is missing.

#### Q8b — `intent_recorded` with blank intent text

```sql
SELECT telegram_id, batch_id, status
FROM attachment_batches
WHERE status = 'intent_recorded'
  AND (intent_text IS NULL OR trim(intent_text) = '');
```

- **Detects:** intent state without durable text.
- **Tables/columns:** batch owner/batch/status/intent_text (does not output text).
- **False positives:** direct DB/tests; production validation should prevent empty intent.
- **Scan/index:** full scan.
- **Output:** owner, batch, status (no text).
- **Interpretation:** integrity anomaly; do not print or copy intent text.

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

- **Detects:** a pending batch already has historical identity evidence.
- **Tables/columns:** batch owner/batch/status; identity batch.
- **False positives:** tests/direct DB; current production writes identity only when moving to `intent_recorded`.
- **Scan/index:** batch owner index + identity PK lookup; group temp B-tree.
- **Output:** owner, batch, status, identity row count.
- **Interpretation:** legacy/corruption; verify whether the row is a reset/import artifact.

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

- **Detects:** clearance marker exists for a terminal batch but does not match the batch owner.
- **Tables/columns:** batch owner/batch/status; settings key/value.
- **False positives:** none expected; invalid/non-numeric marker values also surface because they do not equal the owner string.
- **Scan/index:** batch scan; settings PK lookup.
- **Output:** owner, batch, status, marker value (owner ID only; no secret).
- **Interpretation:** `is_attachment_terminal_cleared` already treats it as false; do not “fix” by overwriting without authorization.

#### Q10 (optional, informational) — Orphan attachment items

```sql
SELECT i.item_id, i.batch_id, i.status
FROM attachment_items i
LEFT JOIN attachment_batches b ON b.batch_id = i.batch_id
WHERE b.batch_id IS NULL;
```

- **Detects:** item rows with no parent batch.
- **Tables/columns:** item id/batch/status; batch id.
- **False positives:** **orphan items are intentionally supported** by the reaper (`mark_attachment_item_reaped` allows a missing parent; `bot/db.py:3070-3103`). This is informational, not automatically corruption.
- **Scan/index:** item scan; batch PK lookup.
- **Output:** item, batch, status.
- **Interpretation:** do not delete blindly; inspect reaper/orphan policy first.

### 4.4 Read-only proof

All 14 audit `SELECT` blocks were executed on a **disposable temporary SQLite database** with anomalous rows. The connection was set to `PRAGMA query_only=ON`; a deliberate `CREATE TABLE` was rejected with `attempt to write a readonly database`; `total_changes` stayed constant before/after the audit queries (`0 -> 0` on the clean schema run). Automated extraction confirmed every audit block starts with `SELECT` and contains no `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, DDL, or transaction-control keyword.

Observed query-plan/index behavior:

- Q1/Q1b/Q2/Q2b/Q7/Q8b: full scans; expected for `trim`/`GLOB`/status predicates.
- Q3/Q4: identity scan + batch PK lookup (`sqlite_autoindex_attachment_batches_1`).
- Q5/Q6: identity PK/scan + temporary B-tree for grouping/count distinct.
- Q8a/Q8c: `idx_attachment_batches_owner` + identity PK lookup + temp B-tree.
- Q9: batch scan + settings PK lookup.
- Q10: item scan + batch PK lookup.

No production database was accessed. The SQL is strictly read-only: no `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, DDL, or transaction mutation.

### 4.5 Operator interpretation summary

| Query | If rows are returned |
| --- | --- |
| Q1/Q1b | Blank conversation evidence; fail-closed; investigate origin. |
| Q2/Q2b | Invalid ID format; legacy/corruption; do not coerce silently. |
| Q3 | Missing batch or owner mismatch; ownership inconsistency. |
| Q4/Q5 | Identity conversation conflict; unresolved states fail closed owner-wide; live/terminal use batch conversation. |
| Q6 | Same chat/message mapped multiple ways; preserve evidence, investigate. |
| Q7 | Unknown status; classification raises integrity error. |
| Q8a/Q8b/Q8c | Legacy invariant violations; preserve rows; review under authorized repair task. |
| Q9 | Clearance marker owner mismatch; treated as not cleared. |
| Q10 | Orphan items are informational; reaper policy already covers them. |

---

## 5. OD-R2 — Reserved-state contract

### 5.1 Producer recheck

Search scope: `bot/`, `automation/`, `tools/`, `main.py`.

| State | Production producer | Evidence |
| --- | --- | --- |
| `pending` | `accept_attachment_item_into_new_batch` / `accept_attachment_item` | `bot/attachments.py:1185-1195`; `bot/db.py:3418-3581` |
| `intent_recorded` | `record_attachment_intent` | `bot/handlers.py:3490`; `bot/db.py:3250-3347` |
| `expired` | `try_transition_attachment_batch_status` from expired acceptance/reaper | `bot/attachments.py:1154-1159`, `bot/attachments.py:1587-1592`; `bot/db.py:2613-2632` |
| `cancelled` | `cancel_pending_attachment_batch` | `bot/attachments.py:1255`; `bot/db.py:2634-2716` |
| `dispatching` | **None** | constants/status sets only |
| `uncertain` | **None** | constants/status sets only |
| `delivered` | **None** | constants/status sets only |
| `rejected` | **None** | constants/status sets only |
| `failed` | **None** | constants/status sets only |

`rejected` also appears as:

- `AcceptOutcome.REJECTED` with value `"rejected"` (`bot/attachments.py:1044-1050`) — a pre-write acceptance result, **not** a batch status.
- `rejected_ineligible` in `processed_updates.outcome` (`bot/update_outcomes.py:34`) — an update outcome, **not** a batch status.

Neither is a producer for `attachment_batches.status = 'rejected'`.

### 5.2 Classification and cleanup

- `ATTACHMENT_BATCH_REJECTED` is in `ATTACHMENT_BATCH_STATUSES` (`bot/db.py:418`, `bot/db.py:424-434`).
- `rejected` is in `ATTACHMENT_BATCH_REAPABLE_STATUSES` (`bot/db.py:439-445`).
- `rejected` is in `ATTACHMENT_BATCH_CLEARABLE_STATUSES` (`bot/db.py:466-470`).
- `rejected` is included in terminal queries (`bot/db.py:2890-2906`).
- `rejected` is not cancellable (`ATTACHMENT_BATCH_CANCELLABLE_STATUSES` excludes it; `bot/db.py:475-478`).
- Reaper treats it as terminal, marks items `reaped`, deletes staged bytes only; it does not delete identity rows (`bot/db.py:3070-3103`; `bot/attachments.py:1336-1357`, `bot/attachments.py:1617-1660`).
- `/attachments_clear` accepts `rejected` and writes a settings marker; the batch status stays `rejected` (`bot/db.py:2920-3001`).
- `has_unknown_attachment_batch_status` uses `ATTACHMENT_BATCH_STATUSES` as the integrity whitelist (`bot/db.py:3003-3016`).

### 5.3 Historical compatibility

- Schema stores `status TEXT NOT NULL DEFAULT 'pending'` with no CHECK constraint (`bot/db.py:1505-1514`), so historical rows can contain `rejected`.
- Removing `rejected` from `ATTACHMENT_BATCH_STATUSES` would make existing rows “unknown” to `has_unknown_attachment_batch_status`; `classify_attachment_routing` would raise `AttachmentBatchIntegrityError`.
- Reaper and clearance sets, direct-DB tests, and Stage B design all depend on the state.
- Removal/repurposing would require a migration/backfill and a compatibility plan; not recommended for Stage A.

### 5.4 Proposed contract wording

```text
"rejected" remains a reserved lifecycle state until a separately authorized Stage B
implementation defines its producer and transitions.
```

Supporting clauses:

- No current production path writes `attachment_batches.status = 'rejected'`.
- It is terminal, reapable, and clearable; `/attachments_clear` is the recovery path.
- It must remain in `ATTACHMENT_BATCH_STATUSES` for historical compatibility.
- A future Stage B producer must write it atomically with ownership/identity checks and must define cleanup/evidence semantics.
- Stage B is **not authorized** by this report.

### 5.5 Documentation locations for later clarification

These are proposed locations only; this task does not edit them.

1. `bot/db.py:401-411` — status comment block: add a line that `rejected` is defined-but-unused/reserved for Stage B.
2. `docs/OPERATIONS_RUNBOOK.md:455-473` — attachment operations section: add a short note that `rejected` has no producer today and is reserved; `/attachments_clear` is its recovery path.
3. `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md:31-40` — per-state table: add “reserved/no producer until Stage B” to the `expired, rejected` row or a note below the table.
4. `docs/proposals/OHB2-P0-STAGED-IMPLEMENTATION-PLAN.md:595-602` and `:756-766` — already define `rejected` and Stage B2; add a cross-reference in the Stage A0/Stage B text if desired.
5. `docs/decisions/OHB2-OWNER-DECISION-PLAN08-MANUAL-ATTACHMENT-TRANSFER.md:135-140` — already says defined-but-unused; preserve it as the canonical cross-reference.

---

## 6. OD-F5 — Notification policy comparison

### 6.1 Actual path (rechecked)

1. `_send_prompt` reaches `add_or_group_outbox` with `block_on_attachment_state` (`bot/handlers.py:3864-3872`).
2. The outbox transaction starts `BEGIN IMMEDIATE` (`bot/db.py:5982`) and reclassifies routing for `{conversation_id}` (`bot/db.py:5991-6003`).
3. If blocking, it rolls back and raises `AttachmentStateChangedAtAcceptance` (`bot/db.py:6004-6009`).
4. `_send_prompt` catches it and calls `_reject_accompanying_text` (`bot/handlers.py:3873-3881`).
5. `_reject_accompanying_text` commits `rejected_ineligible` first (`bot/db.py:3372-3398`) and then attempts one direct `reply_text` (`bot/handlers.py:3534-3562`).

Fresh E2 probe:

```text
guard_raised= live
awaiting_kind_after= reply
outbox_count= 0
batch_status= pending
update_outcome= None
```

This confirms: no prompt outbox row, awaiting state preserved, attachment unchanged; the rejection outcome is written after the guard rollback by `_reject_accompanying_text`.

### 6.2 Policy comparison

#### Option A — Current best-effort notification

- Prompt is not dispatched.
- No prompt outbox row is created.
- Awaiting state remains unchanged.
- Attachment is not cancelled or deleted.
- One direct best-effort rejection notification is attempted.
- Delivery and exactly-once guarantees are **not** provided.

#### Option B — Silent rejection

- No Telegram API call is made for the rejection.
- No user-visible notification is sent.
- Operational observability must be addressed separately (durable outcome/log).
- Prompt/outbox/attachment behavior otherwise matches A.

#### Option C — Durable notification intent

- Rejection remains durable.
- Notification intent is recorded separately (not the prompt outbox).
- Delivery and retry semantics require a defined policy.
- Duplicate and uncertain delivery must be handled explicitly.
- Requires new state/outbox/worker work and separate authorization; this is the D-30 C2 option deferred by the owner.

### 6.3 Recommendation

**Recommend Option A.** It is the current implementation and the owner-approved D-30 C1 policy: `rejected_ineligible` is durable and ack-eligible; the rejection reply is one best-effort Telegram attempt; exactly-once and guaranteed delivery are explicitly not claimed (`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1469-1479`).

Option B is the only choice that guarantees **zero Telegram API calls**; it would supersede D-30. Option C is a new durable-notification design and requires separate authorization. This report does not change the policy.

---

## 7. Owner decision register

**No decision below is approved by this report. All pending statuses remain pending.**

| Decision ID | Proposed decision | Current approval status |
| --- | --- | --- |
| **OD-R1** | **C:** Preserve current behavior; documentation correction and read-only audit | **PENDING** |
| **OD-R1-DOC** | Approve proposed docstring corrections | **PENDING** |
| **OD-R1-AUDIT** | Authorize preparation and later operator execution of read-only audit | **PENDING** |
| **OD-R2** | **A:** Keep `rejected` reserved for Stage B | **PENDING** |
| **OD-F5** | **A:** Retain D-30 best-effort rejection notification | **PENDING** |
| **OD-STAGE-B** | No Stage B authorization | **NOT AUTHORIZED** |

### OD-R1

- **Approval authorizes:** keeping the current routing behavior; a future documentation-only correction; a future read-only audit.
- **Does not authorize:** code changes, new fail-closed blocking, identity-row rewrites, migrations, or Stage B.
- **Consequences of declining:** the documentation gap and corruption-only under-block remain; no audit is performed.
- **Separate implementation task:** yes, if the owner chooses B or wants tests added.

### OD-R1-DOC

- **Approval authorizes:** a documentation-only edit to the two docstrings (and only those).
- **Does not authorize:** code/test changes or behavior changes.
- **Consequences of declining:** operators continue to read an overclaim that terminal/live identity conflicts fail closed owner-wide.
- **Separate implementation task:** yes, docs-only.

### OD-R1-AUDIT

- **Approval authorizes:** preparation and later operator execution of the read-only SQL; no production access by this agent.
- **Does not authorize:** data repair, deletion, migration, or automatic remediation.
- **Consequences of declining:** legacy/corrupt rows remain unknown; no measured risk baseline.
- **Separate implementation task:** yes, ops/audit task.

### OD-R2

- **Approval authorizes:** documentation clarification that `rejected` is reserved and has no producer.
- **Does not authorize:** adding a producer, changing transitions, or Stage B.
- **Consequences of declining:** readers may assume a producer exists or implement one accidentally; historical compatibility remains undocumented.
- **Separate implementation task:** yes, docs-only; Stage B separately.

### OD-F5

- **Approval authorizes:** retaining the current D-30 best-effort notification policy.
- **Does not authorize:** durable notification state, retries, zero-API-call behavior, or code changes.
- **Consequences of declining:** a new policy proposal is required; current behavior should not be changed ad hoc.
- **Separate implementation task:** no if A; yes if B/C/D.

### OD-STAGE-B

- **Status:** **NOT AUTHORIZED**.
- **Approval would authorize:** nothing in this task; Stage B needs its own project scope, design, owner decisions, and authorization.
- **Consequences:** none for this task; Stage B remains blocked.

---

## 8. Implementation sequence after approval

This is a minimal dependency-ordered plan. Independent decisions must not be combined into one implementation task.

1. **OD-R1-DOC — documentation-only correction (separate task).**
   - Apply the two proposed docstring replacements only.
   - No code/test/behavior change.
   - Verify with `python3 tools/check_quality_gates.py` and documentation review.
2. **OD-R1-AUDIT — read-only audit validation and operator instructions (separate task).**
   - Re-validate the SQL on a disposable database.
   - Publish operator instructions and redaction rules.
   - No production execution by the agent; no data repair.
3. **OD-R2 — documentation clarification (separate task).**
   - Add the reserved-state note at the locations in section 5.5.
   - No producer, no state-machine change, no migration.
4. **OD-F5 — no code changes if A is accepted.**
   - Record the policy decision and leave the implementation as is.
   - If B/C/D is selected, stop and create a separate proposal/authorization task; do not change notification behavior ad hoc.
5. **OD-STAGE-B — separate project scope.**
   - Requires its own design, owner decisions, implementation plan, tests, review, and authorization.
   - Do not fold Stage B into any documentation or audit task.

Dependency notes:

- OD-R1-DOC and OD-R2 are independent documentation tasks; they can be sequenced in either order but must not be merged.
- OD-R1-AUDIT depends on OD-R1 (C) being accepted, but its SQL can be reviewed independently.
- OD-F5 A has no implementation dependency.
- Stage B depends on explicit owner authorization and is outside this plan.

---

## 9. Remaining risks and limitations

- **No owner approval yet.** All recommendations remain pending; this report is not an approval artifact.
- **No production audit.** The SQL is prepared and tested only on a disposable database; actual anomaly counts are unknown.
- **No live Telegram test.** F-5 behavior is traced from source and a DB-level probe; no message was sent.
- **No pytest/CI.** Existing tests are cited as coverage references, not fresh passes.
- **R-1 conflict is corruption-only under current writes.** If the owner selects B, a recovery path for `delivered`/`failed` conflicts must be designed before enabling broader blocking.
- **R-2 has no producer.** A future Stage B producer must define transitions, identity/ownership, cleanup, and evidence retention.
- **F-5 is best-effort.** A notification may be lost or duplicated; no exactly-once claim. D-30 documents this.
- **Independent review, owner acceptance, and release remain outstanding.**

---

## 10. Notion update text (prepared, NOT APPLIED)

Notion availability check:

```text
NOTION_TOKEN=UNSET
NOTION_API_KEY=UNSET
NOTION_API_TOKEN=UNSET
NOTION_MCP_TOKEN=UNSET
notion_cli=ABSENT
```

Ready-to-copy entry:

```text
OHB2-DEF001 — Owner Decision Preparation (NOT APPLIED)
Status: DONE (read-only preparation)
Report: docs/audits/OHB2-DEF001-OWNER-DECISION-PREPARATION.md
OD-R1: PENDING (C recommended: preserve current behavior + docs correction + read-only audit)
OD-R1-DOC: PENDING
OD-R1-AUDIT: PENDING
OD-R2: PENDING (A recommended: keep "rejected" reserved for Stage B)
OD-F5: PENDING (A recommended: retain D-30 best-effort notification)
OD-STAGE-B: NOT AUTHORIZED
No implementation, commit, push, PR, CI, deployment, Telegram send, production DB access, or Notion write.
```

**NOT APPLIED.**

---

## 11. Final verification and change proof

Quality gates:

```text
python3 tools/check_quality_gates.py
G1 PASS ... G7 PASS
quality gates: OK
GATES_EXIT=0
```

Final Git baseline after creating this report:

- Branch: `main`
- HEAD: `9c8b47569efac773bdcab4dccbf6baa332ee6cd9` (unchanged)
- Tree: `f9b224b7de1e2714ead5c134f4f1a342b120fbf6` (unchanged)
- Upstream: `origin/main`
- Staged: `0`
- Modified tracked: `7` (same pre-existing files)
- Deleted: `0`
- Untracked: `7` (the original 6 plus this report)
- Ignored entries: `289`
- Tracked diff: `7 files changed, 477 insertions(+), 52 deletions(-)` (unchanged; this report is untracked)

Exact changed-file list for this task:

```text
docs/audits/OHB2-DEF001-OWNER-DECISION-PREPARATION.md   (new, untracked)
```

- No existing file was modified, deleted, renamed, staged, or checked out.
- No commit, amend, push, merge, PR, deploy, CI trigger, or Notion write.
- No production database access, no Telegram account access, no Telegram message.
- All owner decisions remain `PENDING` except `OD-STAGE-B`, which remains `NOT AUTHORIZED`.

**Verdict: DONE (read-only preparation).**
