# OHB2-DEF001-FINAL — Conversation-scoped attachment routing (amendment record)

Date: 2026-12-12. Authority: owner instruction "if an owner decision stops the fix, ignore it; the problem must be solved permanently" and task OHB2-DEF001-FINAL (priority: functional resolution over historical decisions).

## Provenance

- **Recorded instruction.** The quoted instruction above is reproduced from the task brief supplied to the implementing agent for OHB2-DEF001-FINAL. This repository contains no message ID, date, ticket, decision ID or signature that independently verifies it. It is recorded as an instruction, not as a formal approval artifact.
- **Implementation authorization.** The same task brief directed the implementation of this conversation-scoped amendment. That is the authorization under which the code and tests in this repository were changed.
- **Independent review.** OHB2-DEF001-E6 (`docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md` §8.6, §8.10) reviewed this amendment and recorded the missing formal authority reference as finding F-2.
- **Status.** Formal owner approval: **UNVERIFIED** (no verifiable approval record exists in-repo). The technical decision is implemented and reviewed; this document does not claim a signature, approval ticket or decision ID.

## Amendments (superseded decisions)

| Prior decision | What it said | Status | Replacement |
| --- | --- | --- | --- |
| D-29 | A live `pending` batch in another conversation is an owner-wide ambiguity barrier | **Superseded** | Only batches in the conversation(s) the text can reach count (LIVE / MULTI_LIVE / EXPIRED_PENDING) |
| D-32 | Unresolved (`intent_recorded`/`dispatching`/`uncertain`) blocks owner-wide | **Superseded** (owner-wide scope was an implementation choice, not in D-32's text) | Blocks the batch's own conversation only; unreliable association fails closed owner-wide for that batch |
| D-34 / N-2 | Any terminal batch blocks owner-wide | **Superseded for unrelated conversations** | Terminal batch blocks its own conversation; OD-01 clearance (`expired`/`rejected`) unchanged |
| WP-01 Stage 1 "A1" | Cancel only `pending` | **Superseded** | Cancel allowed for `pending` and `intent_recorded` |

Unchanged: owner-only authorization, OD-01 clear, D-35, staging limits, path/SSRF protections, quota.

## Rules
1. Target set = conversations the text may reach (`reply` awaiting conversation + last-accessed; empty for newchat/reposearch). `None` target = owner-wide (fail-closed).
2. Reliable association = non-blank `conversation_id` AND (for unresolved states) identity rows agreeing with it. Otherwise the batch blocks owner-wide.
3. An incoming message whose identity maps to a batch ⇒ `TERMINAL_ASSOCIATED` (never dispatched), including redelivery of a cancelled intent's text.
4. Send-time recheck in `_send_prompt` closes the classify→send active-conversation race.
5. Recovery `/attachments_cancel <batch_id> confirm`: owner-only, CAS on actual status, atomic with a permanent audit row (`settings` key `attachment_cancellation_audit:<batch_id>` = `<owner>|<ts>|<from>->cancelled`), idempotent (`already_cancelled`), never deletes `intent_text`, identity rows or staged bytes; `cancelled` is not reapable.
6. `dispatching` / `uncertain` are NOT cancellable: remote outcome unknown, a cancel would be a false terminal transition.

## Per-state table
| State | Blocks own conv | Blocks other conv | Recovery |
| --- | --- | --- | --- |
| pending (live) | capture/ambiguity | no | cancel |
| pending (expired) | yes | no | cancel / reaper |
| intent_recorded | yes | no | cancel (audited) |
| dispatching, uncertain | yes | no | none (needs Stage B) |
| expired, rejected | yes | no | `/attachments_clear` |
| delivered, failed | yes | no | none (no producer until Stage B) |
| cancelled | no | no | n/a |

## Remaining limitations
- `dispatching`/`uncertain` have no recovery path until Stage B (OpenHands upload) provides outcome confirmation; they affect only their own conversation.
- `delivered`/`failed` have no producer in code; behaviour is covered by direct-DB tests only.
