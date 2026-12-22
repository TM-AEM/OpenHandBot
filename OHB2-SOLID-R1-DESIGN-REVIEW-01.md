# OHB2-SOLID-R1-DESIGN-REVIEW-01

**Task:** Evidence-based, read-only design review of the proposed first SOLID remediation slice — extracting a narrow storage boundary for the Telegram **attachment subsystem**.
**Standard:** "SOLID by default, pragmatism always." Follow `AGENTS.md`.
**Type:** Design investigation only. **No implementation.** Read-only; no production/test/schema changes; no commit/push/merge/deploy/archive.
**Verdict:** **DESIGN REVIEW COMPLETE** (with limitations: same-host; Python 3.13 unavailable; `Database` 327-method surface not individually re-classified — only the attachment subset enumerated here, which is exhaustive for all consumers found via grep).

---

## 1. Task ID and Verdict
- **Task ID:** `OHB2-SOLID-R1-DESIGN-REVIEW-01`
- **Verdict:** `DESIGN REVIEW COMPLETE`
- No implementation, approval, or closure performed or claimed.

## 2. Baseline Commit and Tree (§1)
Verified independently without modifying Git state (used `git ls-remote` to confirm remote reality):

| Item | Value |
|---|---|
| Branch | `arena/1fe69cba-openhandbot` (active) |
| HEAD | `a0b630cd363eef51ccf433f4529c82d9fd3d50bd` |
| Tree | `6a02167f6215de042993db9296bb6f2dc1344fea` |
| Local `main` | `c88890c4…` (arena base, expected) |
| `origin/main` (cached) | `a0b630cd…` ✓ |
| `ls-remote origin main` | `a0b630cd…` ✓ — **no discrepancy; no stop** |
| Working tree | Historical baseline: clean except preserved untracked R3 review artifact and untracked `OHB2-SOLID-ARCHITECTURE-AUDIT-01.md`; the R3 artifact is now at `docs/reviews/OHB2-R3-COVERAGE-TEST-07-INDEPENDENT-REVIEW.md` |
| Stashes / worktrees | none / (main repo + review worktree, both `a0b630c`) |

## 3. Files Inspected
`bot/db.py` (`Database` attachment surface, transactions), `bot/attachments.py` (`AttachmentService`, `AttachmentReaper`, `FileCleanup`), `bot/handlers.py`, `bot/outbox.py`, `bot/polling.py`, `bot/app.py` (wiring), plus `tests/` coverage map. (Mini App / `bot/web*` excluded.)

---

## 4. Current Attachment Storage Dependency Map

The attachment subsystem persists to **two tables**: `attachment_batches` and `attachment_items`, plus `attachment_message_identity` (intent linkage). All access is through the single `Database` class (`bot/db.py:1185`, 327 methods). Production consumers of attachment storage are confined to **4 files**:

```
Database (bot/db.py:1185)  -- concrete, 327 methods, owns SQLite conn + transactions
   ├─ AttachmentService (bot/attachments.py:1191)  self._db  ── reads + accept*/intent*/cancel* (dedupe-entangled)
   ├─ AttachmentReaper   (bot/attachments.py:1464)  self._db  ── pure read + reaping writes ONLY
   ├─ handlers.py        db = context.bot_data["db"]  ── classify/list/clear/intent/owner
   ├─ outbox.py          db  ── get_attachment_batch + list_attachment_items (OUTBOX processing reads)
   └─ polling.py         self.db.commit_batch_outcomes  ── UPDATE-ACK domain (NOT attachment → out of scope)
```

**Scope boundary (critical):** `add_or_group_outbox` (`bot/db.py:5846`) and `commit_batch_outcomes` (`bot/db.py:5499`) are **not** attachment-domain operations. `add_or_group_outbox` is the **outbox** use-case that *reads* attachment state and performs an inline `attachment_batches → dispatching` transition inside its own transaction. `commit_batch_outcomes` is the **update-acknowledgment** domain. Both must stay **outside** the attachment port.

---

## 5. Exact Consumer-to-Database Method Matrix (§3.B)

### 5.1 `bot/attachments.py` — `AttachmentService` (`self._db`)
| Line | Method | Kind | In-port? | Self-tx? |
|---|---|---|---|---|
| 534 | `latest_pending_attachment_batch(telegram_id, conversation_id)` | read | yes | n/a |
| 721 | `list_attachment_items(batch_id)` | read | yes | n/a |
| 836 | `get_attachment_batch(batch_id, telegram_id=)` | read | yes | n/a |
| 913 | `add_attachment_item(...)` | write | yes | yes |
| 956 | `try_mark_attachment_item_stored(...)` | write | yes | yes |
| 1282 | `try_transition_attachment_batch_status(...)` | write | yes | yes |
| 1289 | `get_attachment_batch(...)` | read | yes | n/a |
| 1304 | `accept_attachment_item(...)` | write | **NO** (dedupe+audit) | yes |
| 1313 | `accept_attachment_item_into_new_batch(...)` | write | **NO** (dedupe+audit) | yes |
| 1383 | `cancel_pending_attachment_batch(...)` | write | **NO** (dedupe+audit) | yes |

### 5.2 `bot/attachments.py` — `AttachmentReaper` (`self._db`)  ← **pure-op consumer**
| Line | Method | Kind | In-port? | Self-tx? |
|---|---|---|---|---|
| 1562 | `list_all_attachment_items()` | read | yes | n/a |
| 1573 | `list_all_attachment_batches()` | read | yes | n/a |
| 1589/1599/1619 | `list_attachment_batches_by_status(status)` | read | yes | n/a |
| 1607 | `list_expired_pending_attachment_batches(now_iso=)` | read | yes | n/a |
| 1715 | `try_transition_attachment_batch_status(...)` | write | yes | yes |
| 1724 | `get_attachment_batch(batch.batch_id)` | read | yes | n/a |
| 1771 | `list_attachment_items(batch.batch_id)` | read | yes | n/a |
| 1803/1885 | `mark_attachment_item_reaped(item.item_id)` | write | yes | yes |
| 1848 | `list_all_attachment_batches()` | read | yes | n/a |
| 1862 | `list_attachment_items_by_status(status)` | read | yes | n/a |

### 5.3 `bot/handlers.py` (`db` from `context.bot_data["db"]`)
| Line | Method | Kind | In-port? | Notes |
|---|---|---|---|---|
| 3076 | `classify_attachment_routing(...)` | read-only query | yes | safe inside a txn |
| 3178 | `record_attachment_intent(...)` | write | **NO** (dedupe+identity) | self-tx |
| 3365 | `list_attachment_batches_for_owner(user_id)` | read | yes | 0 direct test files (coverage gap) |
| 3407 | `clear_attachment_terminal_batch(...)` | write | yes | terminal clearance |
| 3502 | `blocking_unresolved_attachment_batches(...)` | read | yes | |
| 3542 | `list_attachment_items(attachment_batch_id)` | read | yes | |
| 3588 | `add_or_group_outbox(...)` | **OUTBOX** | no | inline batch→dispatching |

### 5.4 `bot/outbox.py` (outbox processing reads attachment state)
| Line | Method | Kind | In-port? |
|---|---|---|---|
| 972 | `get_attachment_batch(item.attachment_batch_id, telegram_id=item.chat_id)` | read | yes |
| 977 | `list_attachment_items(batch.batch_id)` | read | yes |

**Minimal operation set the attachment subsystem requires** (pure-table ops, in-port): `create_attachment_batch`, `get_attachment_batch`, `add_attachment_item`, `set_attachment_item_status`, `try_mark_attachment_item_stored`, `mark_attachment_item_reaped`, `mark_attachment_batch_status`, `try_transition_attachment_batch_status`, `latest_pending_attachment_batch`, `list_attachment_items`, `list_attachment_items_by_status`, `list_attachment_batches_by_status`, `list_all_attachment_batches`, `list_all_attachment_items`, `list_expired_pending_attachment_batches`, `list_live_pending_attachment_batches`, `classify_attachment_routing`, `list_attachment_batches_for_owner`, `blocking_unresolved_attachment_batches`, `clear_attachment_terminal_batch`, `has_unknown_attachment_batch_status`, `has_expired_pending_attachment_batch`, `has_terminal_attachment_batch`, `list_terminal_attachment_batches`, `list_cancelled_attachment_batches`, `is_attachment_terminal_cleared`, `message_identity_batch_id`, `get_attachment_item`, `count_attachment_batches`, `count_attachment_items`.
**Out-of-port (keep on `Database`, or extract later into the service):** `accept_attachment_item`, `accept_attachment_item_into_new_batch`, `record_attachment_intent`, `cancel_pending_attachment_batch` (write `processed_updates` + `settings`); `add_or_group_outbox` + `commit_batch_outcomes` (other domains).

---

## 6. Transaction Boundary and Failure-Path Analysis (§3.C)

Transaction ownership is **per-`Database`-method**, internal to SQLite: each write method does `conn.execute("BEGIN IMMEDIATE")` … `conn.commit()` / `conn.rollback()`, with `except Exception: conn.rollback(); raise`.

| Operation | Begin | Ops inside | Commit/Rollback owner | Exception / cancellation | Partial-state visible? | Nested? |
|---|---|---|---|---|---|---|
| `create_attachment_batch` (2526) | implicit+`commit()` | INSERT | method | commit on return | no (single INSERT) | n/a |
| `add_attachment_item` (2569) | implicit+`commit()` | INSERT | method | commit | no | n/a |
| `try_mark_attachment_item_stored` (2667) | `BEGIN IMMEDIATE` | guarded UPDATE `pending→stored` | method | rollback on fail/mismatch | no (CAS rowcount) | no |
| `mark_attachment_batch_status` (2756) | implicit+`commit()` | UPDATE | method | commit | no | n/a |
| `try_transition_attachment_batch_status` (2768) | implicit+`commit()` | CAS UPDATE | method | commit | no | n/a |
| `cancel_pending_attachment_batch` (2789) | `BEGIN IMMEDIATE` | read→CAS UPDATE→audit INSERT→mark_update_outcome(commit=False) | method | rollback+raise | no (atomic CAS + re-read race handling) | no |
| `accept_attachment_item` (3584) | `BEGIN IMMEDIATE` | dedupe-check→sel-check→INSERT item (`WHERE EXISTS`)→mark_processed | method | rollback+raise | no (INSERT guarded by EXISTS) | no |
| `accept_attachment_item_into_new_batch` (3692) | `BEGIN IMMEDIATE` | INSERT batch+item+mark_processed | method | rollback+raise | no | no |
| `record_attachment_intent` (3416) | `BEGIN IMMEDIATE` | UPDATE status+intent→INSERT identity→mark_processed | method | rollback+raise | no | no |
| **`add_or_group_outbox` (5846)** | `BEGIN IMMEDIATE` | classify→**inline** `attachment_batches→dispatching` UPDATE→outbox INSERT→awaiting/expected-routing checks | **this method** | rollback+return 0 / raise | **NO — batch→dispatching done inline in same txn** | **MUST stay single txn** |
| `AttachmentReaper.sweep` (1507/1548) | none (per-call) | sequence of independent `mark_*`/`list_*` | each `mark_*` self-commits | per-call try/except, best-effort | **yes, between calls** (intended: re-sweepable, idempotent) | no |
| `commit_batch_outcomes` (5499) | `BEGIN IMMEDIATE` | outcomes+ack-boundary writes | method | rollback (lifecycle mismatch→no commit) | no | no |

**Key findings:**
1. **Every attachment write is atomic and self-contained**; none relies on an *outer* transaction from its caller. `AttachmentService.accept` calls them sequentially; there is **no outer unit-of-work**. This means a focused port can keep method-scoped transactions intact.
2. **`add_or_group_outbox` is the single place where attachment state is mutated inside a *foreign* transaction.** It does the `batch_id → dispatching` transition **inline** (direct `conn.execute("UPDATE attachment_batches …")`), NOT by calling `try_transition_attachment_batch_status`. This is deliberate: calling a self-`BEGIN IMMEDIATE` port method from within `add_or_group_outbox`'s `BEGIN IMMEDIATE` would raise `OperationalError: cannot start a transaction within a transaction`. **This invariant must be preserved** — the attachment→outbox transition must NOT be moved into a transactional port method invoked by `add_or_group_outbox`.
3. **Reaping is intentionally non-atomic across calls**; partial visibility between `mark_expired` and `mark_attachment_item_reaped` is by design (idempotent, re-sweepable). No nested-txn hazard.
4. Rollback is **explicit** in the 5 `BEGIN IMMEDIATE` methods and **implicit** (SQLite auto-rollback of the open implicit transaction) for the `commit()`-only methods. No behavior depends on a *missing* rollback at the Python level; failures raise after rollback.

---

## 7. SOLID Findings (applied only where it materially helps)

- **SRP (High):** `Database` concentrates attachment + outbox + notifications + inbox + auto-review + completion + refresh. Extracting an `AttachmentStore` seam removes attachment responsibility from the reaper's *dependency* (it still lives in `Database` for now, but consumers stop depending on the 327-method whole).
- **OCP (Low/unchanged):** The attachment *state enumeration* inside `classify_attachment_routing` (db.py:3271) remains a fan-out (audited as OCP-01 in the parent audit); this slice does not address it — correctly out of scope. New attachment *operations* will no longer require touching other subsystems once the port exists.
- **LSP (High/positive):** `Database` and a future `FakeAttachmentStore` are structurally substitutable for the reaper. No behavioral contract is altered; the protocol is a pure read/write surface already honored by `Database`.
- **ISP (High):** `AttachmentReaper` depends on `Database` (327 methods) but uses ~11 attachment methods. The god-object interface is forced on a pure consumer → confirmed ISP violation; the port fixes it.
- **DIP (High):** `AttachmentReaper.__init__` takes `db` (concrete `Database`, `bot/app.py:236`). High-level cleanup logic is bound to SQLite. Introducing `AttachmentStore` and inverting the dependency is the core R1 win.

---

## 8. Boundary Alternatives Compared (§3.C)

| # | Alternative | Coupling ↓ | Txn correctness | Testability | Migration risk | Complexity | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | Keep `Database` interface; improve internal cohesion only | none (still 327-method dep) | unchanged | unchanged (needs `Database` subclass) | none | low | **Reject** — does not meet audit goal |
| 2 | **Narrow attachment storage `Protocol`** | high | safe (method-scoped txn preserved) | high (in-memory fake vs 327-method subclass) | low (structural typing; `Database` already satisfies it; no schema change) | low | **RECOMMENDED (R1)** |
| 3 | Dedicated `AttachmentRepository` class backed by `Database` | high | safe | high | med (new class, call-site churn) | med | Defer — #2 suffices (`Database` already *is* the repo) |
| 4 | Move transaction ownership into an app service | med | **risk** (changes boundaries; needs acceptance-method extraction) | med | high | high | **Not R1** — larger refactor |
| 5 | Smaller: Protocol + keep outbox/service inline (existing `*_nocommit` convention) | high | safe | high | low | low | **RECOMMENDED shape** — the `*_nocommit(conn, …)` pattern (e.g. `_attachment_blocking_selection_kind_nocommit` 3400, `_mark_processed_nocommit`) already supports composing ops inside `add_or_group_outbox`'s txn if ever needed |

No abstraction is introduced merely to satisfy a checklist: the Protocol is justified because (a) a real consumer (`AttachmentReaper`) depends on 327 methods for 11, and (b) tests currently subclass `Database` (~16 `class X(Database)` doubles) to stub one method.

---

## 9. Recommended Minimal Design (§3.D/E, §5)

**Introduce `AttachmentStore` as a `typing.Protocol`** (structural; `Database` satisfies it with no base-class change). Cut **`AttachmentReaper` (+ `FileCleanup` DB usage)** over to depend on `AttachmentStore`. Keep `accept_*`/`record_attachment_intent`/`cancel_pending_attachment_batch` on `Database` (they write the dedupe `processed_updates` + audit `settings` tables — a separate concern, deferred). Keep `add_or_group_outbox` and `commit_batch_outcomes` entirely outside the port.

**Why this is the minimal, safe slice:**
- Every method `AttachmentReaper` calls is in the pure port and is self-transactional → no transaction-boundary change.
- `Database` already implements all port methods → structural satisfaction, zero schema/behavior change, trivial migration.
- The reaper is shielded by an extensive existing suite (`test_attachment_cleanup_expiration_a4.py`, `test_f01_reaper_fs_offload.py`, `test_ohb2_def001_reaper.py`, `test_reaper_thread_affinity.py`).
- It delivers the DIP/ISP win (reaper no longer depends on the god object; tests use an in-memory `FakeAttachmentStore` instead of subclassing `Database`) without touching the correctness-critical outbox/acceptance paths.

**Abstraction shape:** persistence **operations** (granular CRUD + status transitions + queries), **not** complete atomic use-cases. The acceptance *use-case* stays in `AttachmentService`/`Database`.

---

## 10. Proposed Interface / API Signatures (§6)

```python
# bot/attachment_store.py  (new, no behavior change)
from typing import Protocol, runtime_checkable
from .db import (
    AttachmentBatch, AttachmentItem, AttachmentRouting, AttachmentRoutingState,
    ATTACHMENT_BATCH_PENDING, ATTACHMENT_BATCH_EXPIRED, ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_DISPATCHING, ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_ITEM_STORED, ATTACHMENT_BATCH_STATUSES,
)

@runtime_checkable
class AttachmentStore(Protocol):
    # ---- batch lifecycle (reads) ----
    def get_attachment_batch(self, batch_id: str, *, telegram_id: int | None = None) -> AttachmentBatch | None: ...
    def latest_pending_attachment_batch(self, telegram_id: int, conversation_id: str) -> AttachmentBatch | None: ...
    def list_attachment_batches_for_owner(self, telegram_id: int) -> list[AttachmentBatch]: ...
    def list_attachment_batches_by_status(self, status: str) -> list[AttachmentBatch]: ...
    def list_all_attachment_batches(self) -> list[AttachmentBatch]: ...
    def list_live_pending_attachment_batches(self, telegram_id: int, *, now_iso: str) -> list[AttachmentBatch]: ...
    def list_expired_pending_attachment_batches(self, *, now_iso: str) -> list[AttachmentBatch]: ...
    def list_terminal_attachment_batches(self, telegram_id: int) -> list[AttachmentBatch]: ...
    def list_cancelled_attachment_batches(self, telegram_id: int) -> list[AttachmentBatch]: ...
    def has_terminal_attachment_batch(self, telegram_id: int) -> bool: ...
    def is_attachment_terminal_cleared(self, telegram_id: int, batch_id: str) -> bool: ...
    def has_unknown_attachment_batch_status(self, telegram_id: int) -> bool: ...
    def has_expired_pending_attachment_batch(self, telegram_id: int, *, now_iso: str, conversation_ids=None) -> bool: ...
    def blocking_unresolved_attachment_batches(self, telegram_id: int, target_conversation_ids=None) -> list[AttachmentBatch]: ...
    def classify_attachment_routing(self, telegram_id: int, *, now_iso: str,
        chat_id=None, message_id=None, target_conversation_ids=None) -> AttachmentRouting: ...
    def message_identity_batch_id(self, telegram_id: int, chat_id: int, message_id: int) -> str | None: ...
    # ---- item reads ----
    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]: ...
    def list_attachment_items_by_status(self, status: str) -> list[AttachmentItem]: ...
    def list_all_attachment_items(self) -> list[AttachmentItem]: ...
    def get_attachment_item(self, item_id: str) -> AttachmentItem | None: ...
    def count_attachment_batches(self) -> int: ...
    def count_attachment_items(self) -> int: ...
    # ---- writes (each self-transactional, mirrors current Database) ----
    def create_attachment_batch(self, batch_id: str, telegram_id: int, conversation_id: str,
        t0: str, status: str = ATTACHMENT_BATCH_PENDING, now: str | None = None) -> None: ...
    def add_attachment_item(self, item_id: str, batch_id: str, staging_token: str | None = None,
        display_name: str | None = None, size_bytes: int | None = None,
        content_sha256: str | None = None, status: str = ATTACHMENT_BATCH_PENDING,
        now: str | None = None) -> None: ...
    def set_attachment_item_status(self, item_id: str, status: str, *,
        size_bytes: int | None = None, staging_token: str | None = None) -> bool: ...
    def try_mark_attachment_item_stored(self, item_id: str, *, size_bytes: int,
        staging_token: str | None = None, content_sha256: str | None = None,
        now: str | None = None) -> bool: ...
    def mark_attachment_item_reaped(self, item_id: str) -> bool: ...
    def mark_attachment_batch_status(self, batch_id: str, status: str, *, now: str) -> bool: ...
    def try_transition_attachment_batch_status(self, batch_id: str, *, expected_status: str,
        new_status: str, now: str) -> bool: ...
    def clear_attachment_terminal_batch(self, telegram_id: int, batch_id: str) -> object: ...
```

> `Database` already provides every signature above verbatim (verified against db.py:2526–3270, 3500–3584), so `isinstance(Database(...), AttachmentStore)` holds structurally. No method bodies change.

---

## 11. Production Dependency-Wiring Proposal (§7)

`bot/db.py`: add `AttachmentStore` import + annotate (optional, since Protocol is structural). No constructor change.

`bot/attachments.py`:
```python
class AttachmentReaper:
    # BEFORE: def __init__(self, db, db_path, *, store=None): self._db = db; self._store = store or StagingStore(db, db_path)
    # AFTER:
    def __init__(self, store: "AttachmentStore", db_path, *, store_fs=None):
        self._store: "AttachmentStore" = store      # was self._db (concrete Database)
        self._store_fs = store_fs or StagingStore(store, db_path)  # StagingStore already wraps the store
```
`bot/app.py:236`: `reaper = AttachmentReaper(db, config.db_path)` → unchanged (a `Database` is a valid `AttachmentStore`). `StagingStore(db, …)` (app.py:339) already accepts the store.

`AttachmentService` (attachments.py:1205) **stays on `db`** for `accept_*`/`record_attachment_intent`/`cancel_pending_attachment_batch` (deferred extraction). `handlers.py` and `outbox.py` read-query cut-over is **Phase 2** (optional), keeping `add_or_group_outbox` on `Database`.

---

## 12. Required Regression Tests (§3.E, §8)

**Existing protection (must stay green):**
- Lifecycle: `test_attachment_batch_lifecycle_a2.py`, `test_wp01_attachment_lifecycle.py`
- Invalid/nonexistent batch: `tests/test_coverage_ratchet_recovery.py` (R3 target tests), `test_unsupported_attachment_rejection.py`
- Outbox grouping/dispatch: `test_outbox.py`, `test_outbox_commands.py`, `test_f01_deliver_outbox_constrained_claim.py`, `test_r3_prompt_batch_lifecycle.py`
- Cancellation: `test_wp01_stage1_cancellation.py`, `test_wp01_stage1_n1_n2_remediation.py`
- Recovery/reaping: `test_attachment_cleanup_expiration_a4.py`, `test_f01_reaper_fs_offload.py`, `test_ohb2_def001_reaper.py`, `test_reaper_thread_affinity.py`
- Rollback/failure: `test_outbox_pre_cas_recovery.py` (`FailingPendingWriteDb`, `FailingCompletionDb`, …), `test_outbox_tombstone_toctou.py`
- Concurrency/duplicate: `test_outbox_concurrency_28c.py`, `test_attachment_batch_state_routing_f1_1a.py`, `test_attachment_terminal_routing_remediation.py`

**Missing tests required BEFORE implementation:**
1. **`test_attachment_reaper_with_fake_store.py`** — drive `AttachmentReaper` against an in-memory `FakeAttachmentStore` (no SQLite), proving the reaper no longer depends on `Database` (locks in the ISP/DIP win).
2. **Protocol satisfaction test** — `assert isinstance(Database(tmp_path/db_path), AttachmentStore)` (or call each port method on a temp `Database`).
3. **Outbox-invariant regression** — assert `add_or_group_outbox` still opens exactly one transaction and transitions `batch → dispatching` inline (guards the "do NOT move transition into a transactional port method" rule).
4. **`FakeAttachmentStore` parity tests** — the fake must mirror `Database` semantics for the ~33 port methods (so it is a trustworthy double).
5. **Coverage gap:** `list_attachment_batches_for_owner` shows **0** directly-referencing test files — add a focused handler-level test for owner batch listing (currently only exercised indirectly).

---

## 13. Risks, Assumptions, Unresolved Questions (§9)

- **RISK (highest):** Moving the `attachment_batches → dispatching` transition into a self-`BEGIN IMMEDIATE` port method and calling it from `add_or_group_outbox` → `OperationalError: cannot start a transaction within a transaction`. **Mitigation:** keep it inline; add regression test #3.
- **Assumption:** `Database` retains all current methods (no deletion) → structural satisfaction is trivial and non-breaking.
- **Assumption:** `AttachmentReaper` is the only pure-op consumer needed for R1; handlers/read-query cut-over is Phase 2 (optional).
- **Assumption:** `StagingStore(store, db_path)` accepts an `AttachmentStore` (it currently takes `db`); verify at implementation time (low risk — `StagingStore` uses `db` for `db_path`/schema, not attachment queries).
- **Limitation:** Full 327-method surface not re-classified; the attachment subset enumerated here is exhaustive for all consumers found via grep (4 files).
- **Limitation (host):** review ran on the same sandbox/host (Python 3.11.2; 3.13 unavailable). Not an independent-machine review; artifact + workspace isolation hold.
- **Unresolved:** Whether `accept_*`/`record_attachment_intent`/`cancel_pending_attachment_batch` should later move into `AttachmentService` as the transaction owner with a separate `DedupeStore` (Phase 3) — recommended but explicitly **out of R1 scope**.

---

## 14. Phased Implementation Plan + Acceptance Criteria (§5/§10)

- **Phase 0 — Protocol + contract:** Add `bot/attachment_store.py` (`AttachmentStore` Protocol, signatures §10). No behavior change. **AC:** `isinstance(Database(...), AttachmentStore)` true; full suite green.
- **Phase 1 — Reaper cut-over (the R1 slice):** `AttachmentReaper.__init__` takes `store: AttachmentStore`; add `FakeAttachmentStore`; migrate reaper tests to the fake where possible. **AC:** `test_attachment_reaper_with_fake_store.py` passes (no SQLite); all existing reaper/cleanup tests green; `grep` shows reaper no longer imports/uses `Database` directly for attachment ops.
- **Phase 2 (optional, lower priority):** Handlers/outbox read-query cut-over to `AttachmentStore` for `classify_attachment_routing`/`list_*`/`clear_*`, keeping `add_or_group_outbox` on `Database`; add owner-listing test. **AC:** handler attachment-read tests green; outbox transition invariant preserved.
- **Phase 3 (deferred, NOT R1):** Extract `accept_*`/`record_attachment_intent`/`cancel_pending_attachment_batch` acceptance orchestration into `AttachmentService` as transaction owner; split dedupe into `DedupeStore`. Larger; do only after Phase 1/2 stabilize.
- **Phase 4 — Verification:** Re-run targeted suites (reaper/cleanup/outbox/lifecycle) on 3.11; add 3.13 to CI matrix if available; independent review of R1 against this design.

---

## 15. Notion Update Status
**NOT UPDATED.** No app was connected this session (connected-apps note: "the user has no apps connected yet"). The OpenHandBot tracking page `422024c0-325a-8112-a115-c77fa5c38637` and the txtme page were not touched. If Notion is later connected, transcribe §2 baseline, §5 matrix, §9 design, §10 API, §14 plan.

---

## 16. Single Highest-Priority Next Engineering Action
**Implement Phase 1: introduce `AttachmentStore` (Protocol) and cut `AttachmentReaper`/`FileCleanup` over to it (with a `FakeAttachmentStore` for tests).**

*Why before lower-priority refactors:* It is the lowest-risk, highest-leverage slice — it removes the god-object (`Database`, 327 methods) dependency from a real consumer without touching transaction ownership or the correctness-critical outbox/acceptance paths, it is directly shielded by the already-extensive reaping test suite, and it replaces ~16 `class X(Database)` test subclasses with a focused in-memory fake. It establishes the storage seam that every later phase (handler cut-over, then acceptance-method extraction into `AttachmentService`) depends on — while explicitly preserving the one invariant that would otherwise break SQLite (`add_or_group_outbox`'s inline single-transaction batch→dispatching transition must stay inline).
