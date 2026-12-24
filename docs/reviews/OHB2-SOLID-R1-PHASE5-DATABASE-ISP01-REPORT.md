# OHB2-SOLID-R1 Phase 5 — Database ISP-01 audit and narrow ports (2026-12-22)

**Verdict:** `IMPLEMENTED_AND_VERIFIED_LOCALLY`. Two narrow ports added
(`ControlMessageStore`, `ResponseDisplayStore`), annotation-only at the
consumers; no runtime, transaction, schema or wiring change. The remaining
wide/shared consumers were evaluated and deliberately deferred/rejected with
evidence below. Not independently reviewed. No commit, push, PR, merge or
deployment in this task, per its §2.

> **Publication-status note (added 2026-12-23 by
> `OHB2-SOLID-R1-PR11-F1-F2-REMEDIATION`):** the "no commit/push/PR" statement
> above described the state when this report was written and was accurate then.
> It was later superseded: this work was committed as
> `8648d1799e0cf3098192d4c6ddcef62d4c1297c7` and published as PR #11 on
> `arena/44ddc4ce-openhandbot`. The historical findings above are unchanged.
> The F1/F2 remediation (the missing `ResponseDisplayStore` annotation on
> `invalidate_previous_response`, plus a partial-deletion substitution test) is
> implemented and verified locally and is not yet published, pending owner
> authorization.

## Baseline

| Item | Value |
|---|---|
| `main` (verified by fetch + GitHub API this session) | `97fbe764e6f912451e010dd165d65b4eaa97edf9` |
| Tree | `e083c7329d71318ef4630d4dbb6a7d8cc3f58bc8` |
| CI on `main` | run `51028889405`: success (Python 3.11, 3.13, frontend) |
| Session branch | `arena/44ddc4ce-openhandbot` @ `e60f18a…` |
| Working tree before | Phase 4 leftovers preserved untouched: modified `.agent/PROGRESS.md` + untracked Phase 4 report; no stashes |

## Database responsibility map

`Database` (`bot/db.py`, 10,199 lines, ~340 methods) remains the single owner
of the one SQLite connection and of every multi-statement transaction
(`BEGIN IMMEDIATE`, rollback-on-exception, CAS transitions). Its surface
clusters by domain: attachments (batches/items/routing), outbox + creation +
completion leases, notifications/inbox/notifier-pending/retry deadlines,
polling leases + update claims/outcomes, conversation views + callback refs,
remote-deletion witnesses, settings-backed control/response-display state,
watched conversations, processed updates, and legacy auto-review tables.
Splitting the concrete class or moving SQL would relocate transaction
ownership for no behavioral gain (the Phase 3 report's rejected alternative);
Phase 5 therefore only declares *consumer ports* where the evidence shows a
genuinely narrow, exclusively-consumed surface — the Phases 1–3 pattern.

## Consumer-to-method matrix (actual call paths, AST + usage trace)

| Consumer | Where | Distinct `Database` ops | Exclusivity / shape | Decision |
|---|---|---|---|---|
| `AttachmentReaper` | `bot/attachments.py` | 9 | `AttachmentStore` (Phase 1) | Already solved |
| `StagingStore` | `bot/attachments.py` | 4 | `AttachmentStagingStore` (Phases 1–2) | Already solved |
| `AttachmentService` | `bot/attachments.py` | 6 direct (+ declared transitive) | `AttachmentIntakeStore` (Phase 2) | Already solved |
| Outbox delivery reads | `bot/outbox.py` | 2 + 1 reader | `AttachmentDeliveryStore` / `StagedAttachmentReader` (Phase 3) | Already solved |
| `ControlMessageLifecycle` | `bot/control_message.py` | **7** | Single cluster; **no other production module calls any of the 7** | **New `ControlMessageStore`** |
| `invalidate_previous_response` / `track_response_part` | `bot/response_display.py` | **3** | Single cluster; **no other production module calls any of the 3** | **New `ResponseDisplayStore`** |
| `Notifier` | `bot/notifier.py` | 28 | Snapshot + inbox + pending + retry machines | Rejected (Phase 4 evidence: wide protocol, real-DB tests pin SQLite semantics) |
| `OutboxWorker` / `CreationWorker` / `CompletionWorker` + helpers | `bot/outbox.py` | 3 / 2 / 4 at class level, delegating to ~16 free helpers (1–8 ops each, ~33 file-wide) | Aggregate only; per-helper protocols would proliferate | Rejected (aggregate rename / proliferation) |
| `TelegramPoller` | `bot/polling.py` | 11 + 4 `Database` class constants (`CLAIM_*`) | 9/11 exclusive; `get_acknowledgment_boundary` also used by app/handlers, `update_outcome` by handlers | Deferred (see below) |
| `ConversationRefreshService` + `ConversationRefreshWorker` | `bot/refresh.py` | 12 + 3 new = 15 union | Cohesive domain, but long keyword-heavy signatures; callback-ref ops also used by handlers | Deferred |
| `ConversationListStatusService` | `bot/refresh.py` | 2 (`get_setting`/`set_setting`) | Generic settings KV, not a domain port | Rejected (trivial/generic) |
| Remote-deletion functions | `bot/deletion.py` | 9 + 3 `Database` class constants (`REMOTE_*`) + shared `is_deleted` | 8/9 exclusive; `is_deleted` used by 5 modules | Deferred |
| Handlers (free functions) | `bot/handlers.py` | 49 file-wide | Service-locator resolution via `bot_data` (DIP-01) | Rejected here (separate future task) |
| Composition root / startup recovery | `bot/app.py` | ~10 | Constructs and owns the concrete `Database` | Concrete by design |

Test-double evidence: 17 test classes subclass the concrete `Database` to
inject one failure. They concentrate in outbox CAS recovery and notifier
reconcile — exactly the wide surfaces rejected above, where overriding a real
transactional method *is* the semantics under test, so a protocol fake would
obscure rather than isolate. No polling/control/refresh/deletion test
subclasses `Database`; those suites drive real temporary databases.

## ISP violations supported by concrete evidence

1. **Declaration gap (the implemented slice).** `ControlMessageLifecycle` and
   the `response_display` functions depended on the concrete `Database` type
   while using only 7 and 3 operations respectively, each cluster called from
   exactly one production module. Nothing declared the actual contract, so a
   reader (or a test) could not tell which surface was required.
2. **Wide surfaces (documented, not forced into protocols).** Notifier (28),
   outbox aggregate (~33), handlers (49) depend on broad surfaces because
   they orchestrate several `Database` state machines whose atomicity lives
   in `Database` transactions. Typing them against a same-width protocol is
   an aggregate rename, not segregation.

## Alternatives considered and rejected

- **Split `Database` into repository objects with separate connections** —
  rejected: breaks single-connection atomicity (e.g. pending-marker
  reconcile, `add_or_group_outbox`, claim leases) and the documented
  thread-affinity/single-owner invariants (`docs/NOTIFICATIONS.md` §2.4).
- **One protocol per consumer for every row of the matrix** — rejected:
  proliferation (outbox alone would need ~16 helper ports) and wide
  aggregate signatures (Notifier 28, handlers 49) that rename the fat
  interface instead of segregating it.
- **Unit-of-work / transaction-context abstraction (audit R1's AR-01 slice)** —
  rejected for this phase: no demonstrated need beyond the existing
  synchronous-transaction design; would be a speculative concurrency change.
- **Polling / refresh / deletion ports now** — deferred, not rejected on
  principle: polling needs `CLAIM_*` class constants declared as protocol
  attributes and shares two methods with handlers/app; refresh's 15-operation
  union carries long keyword-heavy signatures; deletion needs `REMOTE_*`
  constants plus the shared `is_deleted`. Each is a plausible next slice if a
  fake-driven test need appears, but none clears the "smallest useful set"
  bar alongside the two exclusive clusters implemented here.
- **No refactor at all** — rejected: unlike Phase 4's Notifier (28 ops), these
  two surfaces are narrow *and* exclusive, so the Phases 1–3 pattern applies
  cleanly with signature tests pinning drift.

## Chosen boundaries

`bot/database_ports.py` declares two `runtime_checkable` protocols with
signatures mirrored verbatim from `Database`:

- `ControlMessageStore` (7): replacement marker begin/get/clear, active
  get/set/clear, diagnostic recording.
- `ResponseDisplayStore` (3): `begin_response_input`,
  `record_response_message`, `note_response_delete_error`.

Consumers are typed against them (`ControlMessageLifecycle.__init__`,
`response_display.invalidate_previous_response` / `track_response_part`).
`Database` satisfies both structurally; production wiring in `bot/app.py`
is unchanged. No SQL moved, no new connection, lock, wrapper or factory.

## Verification (external venv `/tmp/ohb-ext-venv`, Python 3.11.2)

| Command | Result | Exit |
|---|---|---|
| `tests/test_database_ports.py` (new: signature equality vs `Database`, structural `isinstance`, in-memory doubles driving both consumers: happy/uncertain fail-closed/persist-failure rollback for control lifecycle; current/stale generation, duplicate-update no-op, previous-parts deletion for response display) | 12 passed | 0 |
| `test_single_active_control_message` + `test_control_message_remediation` + `test_response_display_invalidation` + `test_attachment_store_r1/r2/r3` | 129 passed | 0 |
| `test_notifier` + `test_notifier_final_response` + `test_notifications_pref` | 90 passed | 0 |
| Full suite `--cov=bot --cov=main` | 3713 passed (= 3701 + 12 new), 60 subtests; coverage 10154/11348 = 89.48% | 0 |
| `pyflakes bot/ automation/ tools/ main.py tests/` | clean | 0 |
| `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | clean | 0 |
| `pip_audit -r requirements-dev.txt` | no known vulnerabilities | 0 |
| `tools/check_quality_gates.py`; `git diff --check`; `py_compile` on changed modules | OK / clean | 0 |

Not run locally: Python 3.13 (CI on `main` covers it; no local claim),
live Telegram/OpenHands/database services (never invoked).

## Remaining risks and deferred findings

- Deferred port candidates, in suggested order: `TelegramPoller` surface
  (needs `CLAIM_*` constants modeled), remote-deletion surface (needs
  `REMOTE_*` constants + the shared tombstone read), conversation-refresh
  surface (15 ops). Revisit when a fake-driven test need is demonstrated.
- Handlers' 49-operation aggregate via the `bot_data` service locator
  (DIP-01) remains the largest concrete coupling; separate task by design.
- The outbox/notifier test subclasses of `Database` remain — deliberately:
  they inject failures inside real transactions.
- `Database` itself is unchanged (340 methods, sole transaction owner);
  ISP-01 is mitigated at the two exclusive-consumer boundaries, not solved
  wholesale. The settings-backed control/response state still lives in the
  generic settings table inside `Database`, as before.
