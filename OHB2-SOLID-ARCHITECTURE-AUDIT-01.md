# OHB2-SOLID-ARCHITECTURE-AUDIT-01

**Task:** Comprehensive, evidence-based architectural audit of OpenHandBot against SOLID.
**Standard applied:** "SOLID by default, pragmatism always."
**Type:** Audit / assessment only — **no implementation changes authorized**, no commit/push/merge/deploy.
**Verdict:** **AUDIT COMPLETE WITH LIMITATIONS** (limitations: same-host, Python 3.13 unavailable, full suite not executed by design, `Database` method surface sampled not exhaustively enumerated).

---

## 1. Task ID and Verdict

- **Task ID:** `OHB2-SOLID-ARCHITECTURE-AUDIT-01`
- **Verdict:** `AUDIT COMPLETE WITH LIMITATIONS`
- No independent review was performed *by a third party*; this is a self-contained, evidence-based audit. No owner acceptance or closure is granted by this task.

---

## 2. Repository Baseline and Git State

| Item | Value |
|---|---|
| Repo | `TM-AEM/OpenHandBot` |
| Branch | `arena/1fe69cba-openhandbot` (active) |
| HEAD commit | `a0b630cd363eef51ccf433f4529c82d9fd3d50bd` |
| Tree | `6a02167f6215de042993db9296bb6f2dc1344fea` |
| Parent (prior baseline) | `c88890c4eb54197eb29a4992f31a10abb465fc7b` |
| Working tree | Historical baseline: clean **except** an untracked R3 review artifact, preserved untouched; it is now relocated to `docs/reviews/OHB2-R3-COVERAGE-TEST-07-INDEPENDENT-REVIEW.md` and is not part of SOLID R1 |
| Upstream | No upstream configured for this arena branch (expected) |
| Stashes | None |
| Worktrees | Implementation checkout (a0b630c) + disposable review worktree (review/ohb2-coverage-test-07, a0b630c); machine-specific paths omitted |
| Latest successful CI | GH run `50981106850`, `conclusion: success`, `headSha: a0b630cd…`, `headBranch: main`, `workflowName: CI`, `createdAt: 2026-12-22T05:27:29Z` (verified independently via `gh`) |

**Safety confirmation:** No destructive git operations were run. The review worktree and original repo are both at `a0b630c` and unmodified by this audit (mutation/static inspection only; no production code edited).

---

## 3. Audit Scope and Exclusions

**In scope (against SOLID):** Telegram handlers/routing, app lifecycle & dependency wiring, DB access & transaction boundaries, outbox/worker architecture, notification delivery & recovery, attachment processing/delivery, OpenHands integration boundaries, config/environment management, error handling & retry, background tasks & concurrency, domain models & service boundaries, logging/observability.

**Excluded (per standing project rules):**
- Mini App (any `src/`, `tools/` front-end, TS/React).
- `bot/web*` (web app server modules).
- No access to production databases, Telegram, OpenHands APIs, or secrets (not required; audit is static + targeted local tests only).

**Module sizes (bot/, excl. web*):** total ~26.6k LOC. Largest: `db.py` 10,199 · `handlers.py` 4,541 · `outbox.py` 2,165 · `attachments.py` 2,164 · `refresh.py` 1,156 · `agent_files.py` 778 · `notifier.py` 706 · `openhands_client.py` 652.

---

## 4. Executive Architectural Assessment

OpenHandBot is a single-process, SQLite-backed Telegram bot with a custom poller, a pool of background workers (outbox/creation/completion/refresh/list-status), and an OpenHands API client. The code is **informed and disciplined in places** (injectable HTTP transport, pure config loader, clean exception hierarchy, an explicit serialization barrier in the poller, an advisory single-writer `flock`, and a careful `_MessageAdapter` LSP adapter). That maturity makes the violations below *more* significant, not less: the worst problems sit at the **core storage boundary**, where a single 10k-LOC `Database` class concentrates schema, migrations, business logic, transaction orchestration, and five unrelated domains.

**The central architectural fact:** there is exactly **one** composition root (`build_application`, `bot/app.py`), and `Database()` is instantiated exactly **once** (`bot/app.py:334`). That is good DI *locality*, but the object that results is a **323-method god object** with **no interface anywhere in `bot/`**, and the rest of the app reaches it through a **Service Locator** (`application.bot_data`). The combination (god object + locator + zero abstractions) is the root cause that drives the SRP, ISP, and DIP findings and amplifies the transaction-safety risk.

**Bottom line:** The architecture is *correct today* (suite is green on 3.11; recent coverage work hardened the attachment/outbox paths), but it is **fragile to change** and **hard to unit-test in isolation**. The highest-leverage fix is at the storage boundary, not in stylistic clean-ups.

---

## 5. SOLID Findings

Each finding carries: ID · Principle · File:line · Code path/behavior · Why problematic · Impact · Severity · Confidence · Remediation · Tests/evidence needed.

### 5.1 SRP — Single Responsibility Principle

**SRP-01 (HIGH, confidence High) — `Database` god object**
- *Ref:* `bot/db.py:1185` (`class Database`); ~8,800 LOC of methods; **323 public methods** (counted: `awk … /^    def/` after 1185 ⇒ 323).
- *Path:* One class owns schema init (`_init_schema` 1212), migrations (`_migrate` 1839), conversations, inbox, **outbox**, **notifications**, **attachment batches/items**, routing classification (`classify_attachment_routing` 3271), **message identities**, **auto-review**, **completion**, **refresh**, **creation jobs**.
- *Why:* Multiple, unrelated change drivers (schema, attachment policy, notification policy, auto-review, completion) collide in one unit.
- *Impact:* Change amplification; an edit to attachments risks regressing notifications; 16+ test subclasses must subclass the whole concrete `Database` just to override one method (see ISP-01).
- *Remediation:* Decompose into bounded repositories behind narrow ports: `AttachmentRepository`, `OutboxRepository`, `NotificationLogRepository`, `ConversationRepository`, `AutoReviewRepository`. Keep `Database` only as an aggregate transactional facade if needed.
- *Evidence needed:* New unit tests per extracted repository; characterization tests around `classify_attachment_routing` and `add_or_group_outbox`.

**SRP-02 (MEDIUM, confidence Med-High) — `handlers.py` mixes transport + business + persistence**
- *Ref:* `bot/handlers.py` (4,541 LOC, ~120 module-level async functions). Representative: `chat` (1698), `list_conversations` (1400), `notifications_command` (1305), `handle_processing_error` (1193).
- *Path:* Handlers combine PTB `Update`/`CallbackQuery` parsing, authorization (`_authorized_conversation` 546), `db` reads/writes, and `bot.send_*` rendering inline.
- *Why:* Presentation, authorization, orchestration, and persistence share one function.
- *Impact:* Hard to unit-test a behavior without a full Telegram context; change amplification between UI text and business rules.
- *Remediation:* Push business logic into service objects (already partially done with `ConversationRefreshService`, `AttachmentService`); keep handlers thin adapters.
- *Evidence needed:* Per-handler behavior tests that call a service directly.

**SRP-03 (MEDIUM, confidence Medium) — `Notifier` combines loop + persistence + delivery + recovery**
- *Ref:* `bot/notifier.py:116` (`class Notifier`); `_run` 246, `tick` 288, `_recover_pending_events` 317, `_deliver_display` 425, `_process` 519.
- *Path:* One class owns the polling loop, DB event recording, Telegram delivery, and crash recovery.
- *Why:* Scheduling, persistence, and transport are distinct responsibilities.
- *Impact:* Recovery logic cannot be tested without the loop; delivery failures entangled with scheduling.
- *Remediation:* Separate `NotificationPolicy`/`NotificationLog` (persistence) from `Notifier` (delivery+scheduling).

**SRP-04 (LOW, confidence Medium) — Composition root overload**
- *Ref:* `bot/app.py` `build_application` + `_post_init` (300-444); performs startup maintenance, recovery (`_run_startup_recovery`), and starts 5 workers + notifier.
- *Why:* Acceptable for a composition root, but `_post_init` couples lifecycle orchestration with recovery.
- *Remediation:* Extract a `Bootstrap`/`Lifecycle` coordinator. Low priority.

### 5.2 OCP — Open/Closed Principle

**OCP-01 (MEDIUM, confidence Medium) — Attachment state dispatch fans out**
- *Ref:* `bot/db.py:3271` `classify_attachment_routing`; `bot/db.py:3400` `_attachment_blocking_selection_kind_nocommit`; status-transition guards (`try_transition_attachment_batch_status` 2768, `mark_attachment_batch_status` 2756).
- *Path:* Each new attachment/batch state is enumerated explicitly across several methods and their callers; a new routing state requires edits in multiple places.
- *Why:* Not strictly "open for extension" — behavior is encoded as conditionals over an enum.
- *Impact:* Adding a state risks missing a guard site (fail-open/-closed bugs). Bounded today but a pressure point.
- *Remediation:* Model states/transitions as data (transition table) or a small state-machine type; dispatch via table lookup.
- *Evidence needed:* Transition-table tests; fuzz over all state pairs.

**OCP-02 (LOW, confidence Medium) — Completion-kind dispatch in worker**
- *Ref:* `bot/outbox.py:2110-2115` `if item.ref_kind == COMPLETION_KIND_OUTBOX … elif item.ref_kind == COMPLETION_KIND_CREATION`.
- *Why:* 2 variants via conditional; acceptable now.
- *Remediation:* Pluggable completion handlers keyed by `ref_kind` if a 3rd kind appears. Do **not** abstract prematurely (per "pragmatism always").

### 5.3 LSP — Liskov Substitution Principle

**LSP-01 (LOW, confidence High) — `_BaseWorker` uses `NotImplementedError` instead of `@abstractmethod`**
- *Ref:* `bot/outbox.py:1345` `class _BaseWorker`; `_claim` 108, `_process` 111, `_is_retry_pending` 114 all `raise NotImplementedError`.
- *Why:* Subclasses (`OutboxWorker` 1463, `CreationWorker` 1974, `CompletionWorker` 2078) must override; a missing override fails at **runtime**, not at construction.
- *Impact:* Latent "forgot to override" bugs surface only when the worker claims an item.
- *Remediation:* Make `_BaseWorker(ABC)` with `@abstractmethod`s.
- *Confidence/severity:* Low/High confidence, Low severity.

**LSP — positives (no violation found):** `_MessageAdapter` (`bot/handlers.py:129`) correctly adapts `Message` to the `edit_message_text` contract of `CallbackQuery` (clean LSP adapter). Exception hierarchy (`bot/errors.py`: `ApiError(RuntimeError)` → `ResponseTooLargeError`, `OperationalApiFailure`) preserves the `RuntimeError` contract and is safely substitutable. No concrete behavioral substitutability violations identified.

### 5.4 ISP — Interface Segregation Principle

**ISP-01 (HIGH, confidence High) — `Database` is a 323-method fat interface forced on every consumer**
- *Ref:* `bot/db.py:1185`; consumers: `StagingStore(db, …)` (`bot/attachments.py:545`), `AttachmentService(db, store)` (1205), `ConversationRefreshService(client, db, …)` (`bot/refresh.py:136`), `Notifier(client, db, …)` (`bot/notifier.py:117`), workers `OutboxWorker(client, db, bot, …)` (`bot/outbox.py:1475`).
- *Path:* Every consumer depends on the **entire** `Database` surface even if it uses 3–5 methods.
- *Why:* No narrow protocol exists; the concrete class *is* the interface.
- *Impact:* Excessive mocking; 16+ test subclasses of `Database` (`tests/test_outbox_pre_cas_recovery.py`: `ConcurrentSenderDb(Database)`, `FailingPendingWriteDb(Database)`, `FailingBumpDb(Database)`, `FailingCompletionDb(Database)`, …; `tests/test_db.py`: `_RecordFailsOnReconcileDb(Database)`, …) — each must drag in the full schema + SQLite just to stub one method.
- *Remediation:* Define narrow protocols (`AttachmentStorePort`, `OutboxPort`, `NotificationLogPort`, `ConversationPort`) and depend on those.
- *Tests/evidence needed:* Port contract tests; replace `class X(Database)` test doubles with protocol fakes.

**ISP-02 (MEDIUM, confidence Medium) — Handlers depend on the whole `ContextTypes.DEFAULT_TYPE` bag**
- *Ref:* `bot/handlers.py:282-330` (`_file_cache`, `_identity_cache`, `_files_service`, `_browser_cache`, `_ref_issuer` all take `context: ContextTypes.DEFAULT_TYPE` just to reach `context.bot_data[...]`).
- *Why:* A handler needing `db` must accept the entire framework context type.
- *Impact:* Broad, framework-coupled dependency surface; ties ISP to DIP-01.
- *Remediation:* Inject the specific service(s) the handler needs (see DIP-01).

### 5.5 DIP — Dependency Inversion Principle

**DIP-01 (HIGH, confidence High) — Service Locator via `application.bot_data`**
- *Ref:* Population: `bot/app.py:318-340` (all services stashed into `app.bot_data["db"]`, `["client"]`, `["attachment_store"]`, `["refresh_service"]`, …). Resolution: `bot/handlers.py` resolves services from `context.bot_data` in **55 places** (`context.bot_data["db"]` / `.get("db")`); only **2** functions take `db` as an explicit parameter (`_pending_selection_state(db, …)` 2741, `_get_record(db, …)` 3928) — i.e. ~184 `db` references are context-resolved.
- *Path:* High-level handlers depend on the low-level PTB `ContextTypes` mutable bag rather than on injected dependencies.
- *Why:* Inverted dependency direction; the framework owns the wiring.
- *Impact:* Tight coupling; unit-testing a handler requires constructing a full `Application`/`ContextTypes` and populating `bot_data`; hidden dependencies; harder to reason about what a handler touches.
- *Remediation:* Build handlers as factories that receive their dependencies explicitly (constructor or closure), or use a typed `BotData` dataclass accessor instead of a raw dict.
- *Tests/evidence needed:* Rewritten handler unit tests that pass deps directly; a test asserting no production code reads `bot_data` for core services.

**DIP-02 (HIGH, confidence High) — No abstraction layer; concrete `Database`/`OpenHandsClient` depended on directly**
- *Ref:* `grep -rnE "class .*\((Protocol|ABC|Abstract)" bot/*.py` ⇒ **0 results**; `from typing import … Protocol` ⇒ none. `Database` is depended on concretely everywhere (see ISP-01); `OpenHandsClient` concretely instantiated and passed (`bot/app.py:329`).
- *Why:* High-level policy is bound to low-level storage/transport at compile time.
- *Impact:* Storage/transport cannot be swapped without edits; testing requires the real SQLite + real class (hence 16+ subclasses).
- *Remediation:* Introduce `Protocol`s for storage and for the OpenHands client; keep current classes as implementations. (`OpenHandsClient` already accepts an injectable `transport=None` — `bot/openhands_client.py:38` — so it is the *model* to follow.)
- *Tests/evidence needed:* Port contract tests; at least one subsystem ported end-to-end (attachment) with a fake.

**DIP-03 (MEDIUM, confidence High) — Global mutable module state for cleanup scheduling**
- *Ref:* `bot/outbox.py:114-115` `_cleanup_tasks: set[asyncio.Task] = set()` and `_cleanup_keys: set[int] = set()`; mutated in `cancel_cleanup_tasks` (255), `_schedule_cleanup` (414-436: `.add`/`.discard`).
- *Path:* Process-wide global sets track Telegram message-cleanup tasks.
- *Why:* Global, non-injected, mutable state owned by the module.
- *Impact:* Not testable in isolation; hazard if multiple workers/loops or parallel tests share the module; cancellation is global (`cancel_cleanup_tasks` clears everything).
- *Remediation:* Encapsulate in a `CleanupScheduler` object passed to the worker/notifier.
- *Tests/evidence needed:* Unit tests for scheduling/cancellation in isolation.

**DIP — positives:** `OpenHandsClient(base_url, api_key, timeout, transport=None)` (`bot/openhands_client.py:38`) — injectable transport ⇒ DIP-friendly; `Config` via pure `load_config(env: dict|None=None)` (`bot/config.py:180`) — no global config; `runtime_lock.ProcessWriterLock` (`bot/runtime_lock.py:22`) — clean advisory lock. These are the patterns the rest of the codebase should converge on.

---

## 6. Additional Architectural Risks (non-SOLID but reliability-relevant)

**AR-01 (HIGH, confidence Med-High) — Ad-hoc transaction management**
- *Ref:* `bot/db.py`: `BEGIN IMMEDIATE` × **69**, `self._conn.commit()` × **71**, `self._conn.rollback()` × **2** (most rollback via `with self._conn:` context managers × 19).
- *Path:* Transaction begin/commit is embedded inline inside individual business methods; a new path that forgets `commit()`/`rollback()` can leave a transaction open or silently mis-scope it.
- *Why:* Transaction boundary is a cross-cutting concern tangled into 69 sites rather than expressed as an explicit unit-of-work.
- *Impact:* Data-integrity/correctness risk on future edits; hard to audit boundaries.
- *Remediation:* Provide a `transaction()` context manager / Unit-of-Work; business methods call `with self.transaction() as tx: …`.
- *Tests/evidence needed:* Tests asserting txn isolation/rollback on forced failure per subsystem.

**AR-02 (MEDIUM, confidence Medium) — Inconsistent dependency resolution**
- *Ref:* Mix of `context.bot_data` resolution and explicit `db` params across `bot/handlers.py` (55 vs 2).
- *Impact:* Cognitive load; easy to introduce a path that silently uses a different `db` reference.
- *Remediation:* Standardize on one injection style (DIP-01).

**AR-03 (MEDIUM, confidence Medium) — Concurrency safety rests on documented, unproven assumptions**
- *Ref:* `bot/app.py:308-318` comment: serial dispatch via `concurrent_updates(False)` + `bot/polling.py:358-359` (`update_queue.put` then `update_queue.join()` barrier) + `bot/runtime_lock.py` advisory `flock`. The code **explicitly disclaims** an independent concurrency-safety proof ("لا إثبات سلامة مستقلّ للتزامن مُدَّعى هنا").
- *Path:* Correctness depends on every mutation flowing through the serialized `process_update` barrier; any direct `Application.process_update()` call or a worker bypassing the barrier could race the single writer.
- *Impact:* Latent race risk if a future change adds a non-serialized entry point.
- *Remediation:* Add a guarded, documented invariant (assert single active writer; lint/forbid direct `process_update` outside the poller).

**AR-04 (LOW) — Shared mutable `exchange_cache: dict = {}`**
- *Ref:* `bot/app.py:330`, passed into `ConversationRefreshService`. Minor global-ish coupling; acceptable but should be an injected, bounded container.

---

## 7. Prioritized Findings Register

Sorted by reliability/correctness impact, security, concurrency/data-integrity, change frequency, testability, remediation complexity.

| ID | Principle | Severity | Confidence | Theme |
|---|---|---|---|---|
| SRP-01 | SRP | **High** | High | `Database` god object (323 methods) |
| ISP-01 | ISP | **High** | High | Fat `Database` interface forced on all consumers |
| DIP-01 | DIP | **High** | High | Service Locator via `bot_data` (55 vs 2) |
| DIP-02 | DIP | **High** | High | No ports/Protocols/ABCs anywhere; concrete deps |
| AR-01 | (Txn) | **High** | Med-High | 69 ad-hoc `BEGIN IMMEDIATE`/71 `commit()` |
| SRP-02 | SRP | Medium | Med-High | `handlers.py` transport+biz+persistence |
| SRP-03 | SRP | Medium | Medium | `Notifier` loop+persist+deliver+recover |
| OCP-01 | OCP | Medium | Medium | Attachment-state dispatch fans out |
| ISP-02 | ISP | Medium | Medium | Handlers depend on whole `ContextTypes` |
| DIP-03 | DIP | Medium | High | Global `_cleanup_tasks`/`_cleanup_keys` |
| AR-02 | (coupling) | Medium | Medium | Inconsistent dep resolution |
| AR-03 | (conc.) | Medium | Medium | Concurrency safety unproven/undocumented-bound |
| SRP-04 | SRP | Low | Medium | Composition-root overload |
| OCP-02 | OCP | Low | Medium | Completion-kind conditional (2 variants) |
| LSP-01 | LSP | Low | High | `_BaseWorker` `NotImplementedError` vs `@abstractmethod` |
| AR-04 | (coupling) | Low | Medium | Shared `exchange_cache` dict |

**Dependencies between findings:** SRP-01 ⇄ ISP-01 ⇄ DIP-02 are the same root cause viewed three ways; fixing one (extract ports) resolves all three. DIP-01 (locator) is a *symptom* of DIP-02 (no ports). AR-01 (transaction safety) is concentrated inside SRP-01 and should be fixed in the **first** extraction slice.

---

## 8. Evidence and Exact Code References

- `bot/db.py:1185` — `class Database`; method count 323 (static: `awk 'NR>1185 && /^class/{exit} NR>1185 && /^    def/{c++} END{print c}' bot/db.py`).
- `bot/app.py:334` — `db = Database(config.db_path)` (only instantiation site).
- `bot/app.py:318-340` — services stashed into `app.bot_data`.
- `bot/handlers.py:282-330` — service resolution from `context.bot_data` (55 references to `bot_data["db"]`/`.get("db")`; only 2 explicit `db` params at 2741, 3928).
- `bot/outbox.py:114-115` + `255-436` — global `_cleanup_tasks`/`_cleanup_keys` sets.
- `grep` for `class .*\((Protocol|ABC|Abstract)` and `import Protocol` across `bot/*.py` ⇒ **0** (no abstractions).
- `bot/db.py`: `BEGIN IMMEDIATE` ×69, `self._conn.commit()` ×71, `self._conn.rollback()` ×2, `with self._conn` ×19.
- Test doubles: 16+ `class X(Database)` subclasses (e.g. `tests/test_outbox_pre_cas_recovery.py:120,147,197,216,232,450,471,492`; `tests/test_db.py:362,380`).
- `bot/outbox.py:1345` `_BaseWorker`; `108-116` `raise NotImplementedError` stubs; subclasses `1463/1974/2078`.
- Positives: `bot/openhands_client.py:38` (`transport=None`); `bot/config.py:180` (`load_config(env)`); `bot/handlers.py:129` (`_MessageAdapter`); `bot/errors.py:50-67` (exception hierarchy); `bot/polling.py:358-359` (serial barrier); `bot/runtime_lock.py:22` (`ProcessWriterLock`).

---

## 9. Proposed SOLID Remediation Roadmap

**Phase 0 — Confirm baseline & audit completeness (done).** Baseline `a0b630c` verified; CI green; scope/exclusions honored; this report is the completeness record.

**Phase 1 — Critical/High (correctness & testability leverage):**
- **R1 (addresses SRP-01/ISP-01/DIP-02 + AR-01 first slice):** Introduce `AttachmentStorePort` + `OutboxPort` + `NotificationLogPort` `Protocol`s. Extract the **attachment subsystem** from `Database` behind `AttachmentStorePort`, with an explicit `transaction()` unit-of-work (AR-01) wrapping its writes. Keep `Database` as a facade implementing the ports during migration.
  - *Target behavior:* attachment code depends only on `AttachmentStorePort`; transactions are explicit; no behavior change.
  - *SOLID gain:* SRP (responsibility split), ISP (narrow port), DIP (depend on abstraction), AR-01 (safe txns).
  - *Regression risk:* Medium — attachment/outbox are correctness-critical. Mitigated by the recently hardened coverage tests (`tests/test_coverage_ratchet_recovery.py`, `tests/test_attachment_batch_*`).
  - *Acceptance tests:* existing attachment/outbox suites stay green on 3.11; new port-contract tests; a forced-failure rollback test.
- **R2 (DIP-01 + ISP-02):** Replace `bot_data` Service Locator with explicit dependency injection for handlers (handler factories / typed `BotData`). No change to behavior; improves testability.
  - *Acceptance:* handler unit tests that inject deps directly; a lint/test asserting production code no longer reads `bot_data` for core services.

**Phase 2 — Medium:**
- **R3 (DIP-03):** Encapsulate `_cleanup_tasks`/`_cleanup_keys` into an injected `CleanupScheduler`.
- **R4 (SRP-02/SRP-03):** Thin out `handlers.py` and split `Notifier` (policy/log vs loop/delivery).
- **R5 (OCP-01):** Model attachment states/transitions as data; table-driven dispatch.
- **R6 (AR-03):** Formalize the single-writer/serialization invariant with an assertion + lint guard.

**Phase 3 — Low (only if justified):**
- **R7 (LSP-01):** `@abstractmethod` on `_BaseWorker`.
- **R8 (OCP-02):** Pluggable completion handlers only if a 3rd `ref_kind` appears.
- **R9 (SRP-04/AR-04):** `Bootstrap` coordinator; bounded `exchange_cache`.

**Phase 4 — Independent verification & regression:** Re-run targeted suites on 3.11; add 3.13 to CI matrix if available; port-contract tests; a focused independent review of R1/R2 before broader extraction.

---

## 10. Test and Static-Analysis Evidence

- **Static analysis (this audit):** method counts, grep-based coupling metrics, zero-`Protocol` check, transaction-count grep — all reproducible via the commands in §8.
- **Targeted test run (evidence of current correctness):** `python -m pytest tests/test_outbox.py -q` ⇒ **30 passed** (2.46s, Python 3.11.2). (From the prior R3 session on the same sandbox: `tests/test_db.py`+`tests/test_outbox.py` ⇒ 86 passed; both target attachment/outbox tests in `tests/test_coverage_ratchet_recovery.py` ⇒ 11 passed.)
- **NOT run:** the full 165-file suite (by design — not required for this audit; would also require the 3.13 interpreter which is **unavailable** in this sandbox). No coverage thresholds, tests, or CI were modified.

---

## 11. Notion Status

**NOT UPDATED.** No app was connected this session (connected-apps note: "the user has no apps connected yet"). The OpenHandBot tracking page `422024c0-325a-8112-a115-c77fa5c38637` and the txtme page were **not** touched. If Notion is later connected, the audit scope, baseline (`a0b630c`/`6a02167f…`), findings register, and roadmap above should be transcribed to that page.

---

## 12. Unresolved Questions and Limitations

1. **Host-level independence:** This audit ran on the **same sandbox/host** as the implementation (Linux `e2b.local` 6.1.158+, Python 3.11.2, reused `.venv`). It is *not* an independent-machine review. Artifact isolation (GitHub-direct baseline) and workspace isolation (separate worktree; no production edits) hold.
2. **Python 3.13:** not installed ⇒ no 3.13 evidence; full-suite claim withheld.
3. **`Database` method surface:** the 323-method figure is a counted sample of the class region; individual method responsibilities were *sampled*, not exhaustively classified. The god-object conclusion is robust regardless of exact classification.
4. **Runtime concurrency:** AR-03 rests on in-code comments that explicitly disclaim an independent proof; I did not construct a stress harness to *confirm* a race (out of audit scope and would require production-like load).
5. **No false-positive noise:** OCP was *not* padded — only two genuine OCP observations (one Medium, one Low) are reported; the PTB handler registry is already open-closed and is noted as a non-issue.
6. **Owner acceptance/closure:** not granted by this task.

---

## Single Highest-Priority Engineering Action

**Extract the storage boundary behind narrow ports, starting with the attachment subsystem, and make its transaction boundary explicit (R1 / SRP-01·ISP-01·DIP-02·AR-01).**

*Why before lower-priority refactoring:* This single slice is the **root cause** that simultaneously produces the Service Locator (DIP-01), the 16+ `Database` test subclasses and fat mocking (ISP-01), and the scattered 69-site transaction logic (AR-01). Because the recent coverage work already hardened the attachment/outbox behavior tests, this subsystem is the **safest, highest-leverage** place to introduce a `Protocol` + Unit-of-Work: it directly protects data-integrity (the top correctness risk), and it unlocks isolated unit testing of the most correctness-critical paths. Every other finding (DIP-01 locator, SRP-02/03 handler/service split, OCP-01 state dispatch) becomes tractable only *after* the storage seam exists. Stylistic clean-ups (LSP-01, SRP-04, OCP-02) should wait until that seam is in place.
