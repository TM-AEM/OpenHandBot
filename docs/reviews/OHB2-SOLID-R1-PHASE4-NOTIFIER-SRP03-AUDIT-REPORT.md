# OHB2-SOLID-R1 Phase 4 — Notifier SRP-03 audit (2026-12-22)

**Verdict:** `NO_REFACTOR_JUSTIFIED`. No production code, test, schema or wiring change.
Not independently reviewed (`INDEPENDENT_REVIEW_BLOCKED` by the owner's rule: one review
after all phases). No commit, push, PR, merge or deployment in this task, per its §2.

> **Publication-status note (added 2026-12-23 by
> `OHB2-SOLID-R1-PR11-F1-F2-REMEDIATION`):** the "no commit/push/PR" statement
> above described the state when this report was written and was accurate then.
> It was later superseded: this audit was committed as
> `8648d1799e0cf3098192d4c6ddcef62d4c1297c7` and published as PR #11 on
> `arena/44ddc4ce-openhandbot`. The audit findings above are unchanged; this
> note makes no change to the Phase 4 verdict.

## Baseline

| Item | Value |
|---|---|
| `main` (verified by fetch + GitHub API this session) | `97fbe764e6f912451e010dd165d65b4eaa97edf9` |
| Tree | `e083c7329d71318ef4630d4dbb6a7d8cc3f58bc8` |
| CI on `main` | run `51028889405`: success (Python 3.11, 3.13, frontend) |
| Session branch | `arena/44ddc4ce-openhandbot` @ `e60f18a8b74e0ba7a03a0a986275c15373137cad` (documentation-only commits from the earlier import/publish tasks; the only diff vs `main` is `.agent/PROGRESS.md`) |
| Working tree before this task | clean; no stashes; no untracked files |

Phases 1–3 pattern (for reference): narrow consumer protocols declared in
`bot/attachment_store.py`, satisfied structurally by `Database`, annotations only where
the consumer surface was genuinely narrow (9, 4+8 and 2+1 operations). Transaction
ownership stayed in `Database` throughout.

## Responsibility map (actual call paths in `bot/notifier.py`, 706 lines)

Production callers: only `bot/app.py` constructs `Notifier(client, db, bot, chat_id, …)`,
calls `start()` at composition and `await stop()` at shutdown. Nothing else in `bot/`
calls any other `Notifier` member.

| Responsibility | Where it actually lives | Notes |
|---|---|---|
| Scheduling / loop | `start` / `stop` / `_run`; `tick()` is the awaitable per-cycle seam | `_run` only adds sleep + per-cycle exception isolation |
| Fetch / pagination | `_fetch_all` | Isolated method; raises `ApiError` before any state write on malformed/repeated cursors |
| Policy / orchestration | `tick` + `_process` | First-run baseline, enabled flag, eligibility (`terminal and notified_status != status`), retry budget, shared-transition skip, disabled-suppression |
| Event recording | `_record_inbox_event` / `_record_inbox` / `_proactive_event_key` | Event-first write before any send; idempotency key `(conversation, kind, transition_seq)` |
| Message composition | `format_notification`, `_compose_message` (module-level pure functions) | Already fully separated from delivery; reply text is re-read at delivery time, never stored in the inbox row |
| Delivery execution | `_final_reply`, `_deliver_display` → `bot/sender.send_long` (+ `bot/response_display` tracking for `finished`) | Already isolated methods; tests fake `client.get_final_reply` and `bot.send_message` at this boundary |
| Recovery | `_recover_pending_events` + `_deliver_pending_event` | Claim lease, tombstone fail-closed skip, superseded-transition handling, exhaustion marking |
| Persistence | **Delegated entirely to `Database`** — `Notifier` contains no SQL | 28 distinct `Database` operations (snapshot, inbox, pending marker, retry deadlines, transition epochs) |

## Contracts that must remain unchanged (all verified in code + tests)

- Event-first recording before any Telegram send; durable row survives delivery failure.
- Write-ahead pending marker after Telegram ack, then atomic reconcile
  (`set_notifier_pending` → `reconcile_notifier_pending`); the marker is reconciled
  **before any new send** on the next cycle. At-least-once, explicitly not exactly-once:
  the ack-to-record window can still duplicate after a crash inside it.
- **No-`await` critical section**: in `_process`, from pending reconciliation to the
  fresh snapshot read there is no `await` (single-notifier/single-loop invariant),
  pinned by `test_notifier_reconcile_to_snapshot_has_no_await`.
- **Single writer**: `test_notifier_pending_has_only_one_production_writer` pins
  `set_notifier_pending` calls to `bot/notifier.py` only.
- Sequential per-conversation processing in `tick` (pinned by
  `test_tick_processes_conversations_sequentially`).
- `RetryAfter` is scheduling, not failure (persistent per-conversation deadline on the
  main path, per-event deadline on the recovery path; no attempt consumed).
- Tombstoned (locally deleted) conversations are never notified; the recovery path
  fails closed on tombstone-read errors.
- Late snapshot read inside `_process` (stale-snapshot window closed deliberately).

## Candidate seams evaluated — and why each is rejected

### 1. `NotificationLog` / persistence extraction, or a wide store protocol

The audit's suggested remediation. Rejected on evidence: `Notifier` delegates to **28**
distinct `Database` operations across four state machines (snapshot, inbox, pending
marker, retry deadlines). A protocol would duplicate 28 signatures for annotation-only
value (compare Phase 3's genuinely narrow 2+1), and an extracting wrapper would merely
forward calls while still needing the same `Database`. Tests already exercise the real
SQLite semantics (claim leases, atomic reconcile, rollback) against a temporary
`Database` — a fake implementing 28 methods would obscure exactly the behavior under
test. It would also relocate the pinned single-writer call site for no behavioral gain,
mirroring Phase 3's rejection of moving `accept_*` transactions out of `Database`.

### 2. `NotificationPolicy` extraction

The policy decisions (first-run, eligibility, enabled suppression, retry budget) are
interleaved with persistence writes that must happen in a fixed order, and the snapshot
must be read *late* inside `_process` (after fetch, inside the no-`await` window). A
pure policy extracted from that flow would either consume a stale snapshot (reopening
the documented duplicate window) or still receive `Database` — plumbing without
separation.

### 3. Delivery-executor extraction (`_final_reply` + `_deliver_display` + compose)

The strongest candidate: both `_process` and `_deliver_pending_event` run
fetch-reply → compose → send. Rejected as not justified at this size: the sequence is
already two small, single-purpose methods plus pure compose functions; the duplicated
glue is a few lines, while the *outcome handling* around the send intentionally
**diverges** between paths (main path: per-conversation retry deadline, retry-counter
bump, snapshot upsert preserving `notified_status`; recovery path: claim lease,
per-event deadline/attempt, delivered marking, CAS record-if-current). An executor
would still leave all of that in `Notifier`, so the class would keep the complexity
and gain only a relocation of ~45 lines behind new constructor plumbing
(`client`, `db`, `bot`, `clock`) — touching the write-ahead window for no demonstrated
testability gain: existing tests already fake the client and bot at the
`get_final_reply` / `send_message` boundaries and drive every delivery outcome through
`tick()`.

### 4. Recovery extraction (`_recover_pending_events` + `_deliver_pending_event`)

The audit's stated impact — "recovery logic cannot be tested without the loop" — does
not hold in the current code: `tick()` is directly awaitable without `start()`/`_run`,
and `tests/test_coverage_ratchet_recovery.py` calls `_recover_pending_events()`
directly. Recovery also depends on the same clock, tombstone check, delivery methods
and `record_notification_sent_if_current` coordination as the main path; extracting it
re-plumbs all of them. The method boundary that already exists is the seam the tests use.

### 5. Loop/scheduling extraction

`start`/`stop`/`_run` are ~20 lines; `tick()` is already the injectable seam every
test uses. Nothing to gain.

## Decision

**No code change.** SRP-03's responsibilities are already separated at the seams that
matter and are actually exercised: composition (pure functions), fetch (isolated
method), delivery execution (isolated methods behind `send_long`), recovery (isolated
method pair, directly testable), scheduling (`tick`), and persistence (delegated to
`Database`, which owns every transaction on its single connection). What remains
combined in `Notifier` is the *orchestration state machine itself* — event-first
ordering, write-ahead pending reconciliation, and the no-`await` window — whose steps
must stay interleaved for the documented at-least-once guarantees. Splitting it would
move risk into the most safety-critical sequences in the module for no demonstrated
benefit, contrary to the task's anti-overengineering constraints.

Revisit triggers (evidence that would justify a future extraction): a second transport
channel besides Telegram, a second consumer of the notification store, a move to
multi-process/multi-writer deployment (which would need CAS on the snapshot write
anyway), or a demonstrated test that cannot be expressed through the current seams.

## SOLID assessment

| Principle | Result |
|---|---|
| SRP | No extraction: orchestration steps are one state machine bound by the single-owner/no-`await` invariants; sub-responsibilities already sit behind invocable seams |
| OCP | No speculative extension point added; no second channel or consumer exists |
| LSP | Unchanged (no behavior or interface change) |
| ISP | A 28-method store protocol rejected as a wide interface; `Database` remains the honest dependency |
| DIP | Already injected (`client`, `db`, `bot`, `clock`, `allowed_chats`); tests substitute fakes at the client/bot boundaries and a real temporary `Database` for persistence semantics |

## Verification (external venv `/tmp/ohb-ext-venv`, Python 3.11.2 — same interpreter as Phases 1–3)

| Command | Result | Exit |
|---|---|---|
| Notifier-focused group (`test_notifier`, `test_notifier_final_response`, `test_notifications_pref`, `test_notifications_controls`, `test_n1002_notifier_disabled_recovery`, `test_f02_notifier_return`, `test_wp07_f1_notification_failure`) | 132 passed | 0 |
| Related regression (`test_f1_tombstone_enforcement`, `test_response_display_invalidation`, `test_resurrection_fix`, `test_audit_remediation_f01_f07`, `test_coverage_ratchet_recovery`) | 136 passed | 0 |
| Full suite `--cov=bot --cov=main` | 3701 passed, 60 subtests; coverage 10136/11330 = 89.46% (unchanged) | 0 |
| `pyflakes bot/ automation/ tools/ main.py tests/` | clean | 0 |
| `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | clean | 0 |
| `pip_audit -r requirements-dev.txt` | no known vulnerabilities | 0 |
| `tools/check_quality_gates.py` | OK (G1–G7) | 0 |
| `git diff --check`; `py_compile bot/notifier.py` | clean | 0 |

Not run locally: Python 3.13 (CI on `main` run `51028889405` covers 3.11/3.13/frontend;
no local 3.13 claim is made), live Telegram/OpenHands (never invoked).

## Remaining risks and open questions

- SRP-03 stays open in `OHB2-SOLID-ARCHITECTURE-AUDIT-01.md` as an accepted,
  evidence-deferred finding; the wide `Database` dependency (ISP-01 territory) is
  unchanged and remains the larger coupling, out of this phase's scope.
- The at-least-once window and the single-loop/single-writer deployment invariant are
  unchanged and remain documented limitations (`docs/NOTIFICATIONS.md` §2.4, §4.5).
- Pre-existing documentation drift observed during the audit, out of scope here:
  `docs/NOTIFICATIONS.md` §2 still diagrams a separate Watcher component and
  `bot/watcher.py` does not exist in the current tree (the Notifier is the only
  proactive producer, per `README.md`). Recommend a separate documentation task.
- The two thin public wrappers `record_notification_sent[_if_current]` on `Notifier`
  have no production caller besides the internal CAS call; left untouched (public
  interface preservation).
