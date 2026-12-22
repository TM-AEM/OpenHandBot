# OHB2-SOLID-R1 Phase 3 — attachment persistence and outbox boundaries (2026-12-22)

**Verdict:** `IMPLEMENTED_AND_VERIFIED_LOCALLY`. Committed on the session branch, not published, not independently
reviewed (`INDEPENDENT_REVIEW_BLOCKED` by the owner's rule: one review after all phases).

## Baseline

| Item | Value |
|---|---|
| `main` | `bb4ee26ff8aaf4f06c996fd64853f61e0a46530c` |
| Tree | `a12cb51b919f545b9b939d1db2d3b05fb5e0b48a` |
| CI | run `51016800730`: success (Python 3.11, 3.13, frontend) |
| Phase 2 | the `main` commit itself; no separate Phase 2 branch exists on `origin` |
| Phase 1 and 2 present | `bot/attachment_store.py` holds all three protocols; `tests/test_attachment_store_r1.py` and `_r2.py` exist |
| Work branch | `arena/1f3c4d07-openhandbot` (session branch, used instead of `agent/*`) |

## Acceptance criteria

1. Delivery's attachment dependency is declared and drivable without SQLite.
2. No runtime, schema, transaction-ownership or security-default change.
3. Rollback and single-winner behaviour of batch acceptance are pinned by tests.
4. Lint, security checks, full suite, coverage ratchet and quality gates pass.

## Design analysis

### Ownership and dependency direction

| Step | Owner | Persistence use |
|---|---|---|
| Intake | `AttachmentService` (`AttachmentIntakeStore`) | atomic `accept_*`, cancel |
| Staging | `StagingStore` (`AttachmentStagingStore`) | row-first insert, stored CAS |
| Cleanup | `AttachmentReaper` (`AttachmentStore`) | CAS transitions, reaped mark |
| Acceptance for send | `Database.add_or_group_outbox`, called by `handlers._send_prompt` | batch -> `dispatching` plus outbox row |
| Delivery | `outbox._upload_attachment_batch` | two reads; was untyped |
| Outcome | trigger `trg_outbox_attachment_update` | outbox status mirrored into the batch |

### Transaction boundaries

`Database` owns every multi-statement transaction, because it owns the one connection
(`sqlite3.connect(..., check_same_thread=False)`, WAL, `busy_timeout=5000`). There is no Python
lock. Safety on that connection rests on synchronous methods (no `await` inside a transaction)
called from the event-loop thread (guarded by `tests/test_db_thread_affinity.py`).
`BEGIN IMMEDIATE` takes the write lock before the first read, so other connections wait and then
see committed state. A nested `BEGIN` on the same connection raises `OperationalError`.

| Transaction | What must be atomic |
|---|---|
| `add_or_group_outbox` | update dedupe, attachment guard, batch checks, batch -> `dispatching`, one-shot state, outbox row, processed mark |
| `accept_attachment_item[_into_new_batch]` | dedupe, batch re-check, item (and batch) insert, processed mark |
| `record_attachment_intent`, `cancel_pending_attachment_batch` | ownership and state re-check, transition, audit, processed mark |
| `try_mark_attachment_item_stored` | item, parent batch and deadline conditions plus update |
| outbox status update | the trigger runs inside the same statement |

Failure: `add_or_group_outbox` rolls back on any `Exception`; every reject path rolls back and
returns 0 or raises. Duplicates: processed `update_id`, Telegram message identity, the
existing-row check and the unique index `ux_outbox_attachment_batch`. Retry: a pre-send retry
returns the outbox row to `pending` and the batch stays `dispatching`; `unknown` is not retried
and maps to `uncertain`.

## Decision

**Implemented (small):** `AttachmentDeliveryStore` (two reads) and `StagedAttachmentReader` (one
byte read), applied as annotations on `_upload_attachment_batch`. The value is modest and
specific: the last attachment consumer now has a declared boundary, and its local reject branches
have direct tests.

**Rejected:**

- Moving `accept_*`, intent or cancel transactions into `AttachmentService` (listed as a deferred
  Phase 3 in `OHB2-SOLID-R1-DESIGN-REVIEW-01.md`). The service would need the raw connection or
  SQL, and the processed-update mark must stay in the same transaction.
- Moving `add_or_group_outbox` or the batch transition behind an attachment repository: two
  transaction owners, or a nested `BEGIN`.
- Splitting `Database`: size alone is not a boundary; all these writes share one connection.
- Protocols for handler attachment reads: handlers already need the whole `Database` for other
  work, so an annotation there would not remove a dependency.

## SOLID assessment

| Principle | Result |
|---|---|
| SRP | Delivery reads attachments; the outbox row and trigger record outcomes. `Database` remains large (audit SRP-01, still open) |
| OCP | No new extension mechanism; none has a second production use |
| LSP | Signature equality with production is tested; doubles honour the ownership filter |
| ISP | Delivery declares exactly the two reads and one byte read it uses |
| DIP | `outbox` depends on protocols for this path, not on `StagingStore`. No static type checker runs in CI, so the tests are the enforcement |

## Verification

Environment: Python 3.11.2, venv outside the repository.

| Command | Result | Exit |
|---|---|---|
| `python -m pytest -q tests/test_attachment_store_r3.py` before implementation | collection `ImportError` (red) | not captured |
| same, after | 19 passed | 0 |
| 30 repeats of the two-connection test | no failure | loop |
| attachment, outbox, agent-file, reaper, lifecycle, thread-affinity and manifest groups | 1039 passed | 0 |
| `python -m pytest -q --cov=bot --cov=main` | 3701 passed, 60 subtests | 0 |
| coverage (compared by hand with the CI ratchet) | 10136/11330 (89.46%) vs 8292/9321 (88.96%) | n/a |
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | clean | 0 |
| `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | no findings | 0 |
| `python -m pip_audit -r requirements-dev.txt` | no known vulnerabilities | 0 |

Mutation probes (restored afterwards): an early commit after the batch transition failed 2 tests;
removing the conversation check failed 1; removing the digest check failed 1.

UNVERIFIED: Python 3.13, CI on this change, live Telegram or Agent Server, frontend (untouched).

## Remaining work and risks

- No further attachment-persistence implementation phase is justified by this audit.
- Open findings from `OHB2-SOLID-ARCHITECTURE-AUDIT-01.md`, none scheduled here: SRP-01..04,
  OCP-01..02, LSP-01, ISP-01..02, DIP-01..03 (partly narrowed for attachments). Suggested next
  target outside this subsystem: SRP-03 (`Notifier`), after its own audit.
- Pre-existing, unchanged: delivery filters batch ownership with `item.chat_id`, which assumes a
  private chat (fail-closed otherwise); the shared connection relies on thread affinity rather
  than a lock.
- Then: owner approval to publish, and the single independent review.
