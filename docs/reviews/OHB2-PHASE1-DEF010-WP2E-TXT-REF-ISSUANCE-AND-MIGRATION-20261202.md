# OHB2-PHASE1-DEF010-WP2E — TXT Reference Issuance and Migration

- **Task ID:** `OHB2-PHASE1-DEF010-WP2E-TXT-REF-ISSUANCE-AND-MIGRATION`
- **Parent:** `OHB2-PHASE1-DEF010-WP2-STATUS-COST-COPY-FULL-TXT-CALLBACK-MIGRATION`
- **Date:** 2026-12-02
- **Verdict:** `DONE-LOCAL` — Phase 1 local implementation and E0–E4 validation only.
  Not committed, not staged, not pushed, no CI, no independent review, no owner acceptance,
  no publication. The WP-2 aggregate is **not** closed by this report.

## 1. Baseline audit

| Item | Value |
|---|---|
| Repository | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-W5myGSFrpne5YO2xFy4vF` |
| HEAD | `222bd46cb0388ec0f3b4cd6997d8314ab6b17c98` |
| Upstream | none |
| Staged | 0 |
| Modified before WP-2E | 24 (cumulative WP-2A/B/C/D) |
| Untracked before WP-2E | 3 (WP-2A, WP-2C, WP-2D reports) |
| Deleted | 0 |
| Ignored | 11 |
| `git diff --shortstat` before | `24 files changed, 1303 insertions(+), 128 deletions(-)` cumulative |
| `.coverage` | 61,440 bytes, mtime `2026-12-02 22:40:45` — preserved |
| `coverage.json` | 871,688 bytes, mtime `2026-12-02 22:06:30` — preserved |
| `.pytest_cache` | mtime `2026-12-02 21:09:16` — preserved; all runs used `-p no:cacheprovider` |
| Coverage data | written to `/tmp/wp2e/.coverage`, never to the repository artifact |

The Rev 3 specification exists at
`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md` (73,028 bytes). Its §6.2 ordering,
§10.2 producer/consumer inventory, and §16.3 TXT row were read before editing.

## 2. TXT inventory before and after

### 2.1 Before edits

| Layer | Lines | Files | Classification |
|---|---:|---:|---|
| `bot/` | 4 | 3 | registry shape, raw TXT issuer, handler docstring, handler registration |
| `tests/` | 46 | 7 | executable fixtures, builder `refs=None` assertions, negative cases, helper/prefix markers |

The actual production consumer was `send_reply_txt` with
`conversation_id = q.data.split(":", 1)[1]`; that line contains no literal `txt:`, so a
literal-only grep undercounts the consumer.

Production TXT is emitted by `conversation_actions` whenever `has_reply=True`. Refresh calls
the same builder with `refs=self._ref_issuer(target)`, so TXT **is** emitted during refresh.
`view_fingerprint` previously normalized only `status`, `cost`, `copy`, and `full`.

### 2.2 After edits

| Layer | Lines | Files |
|---|---:|---:|
| `bot/` | 5 | 3 |
| `tests/` | 42 | 8 |

The test line count decreased because executable raw fixtures were replaced with runtime
helpers; one new file (`tests/cb_refs.py`) now contains the shared helper. The production
count increased by one because both the explicit raw fallback and the issued-ref path exist.

Every remaining TXT occurrence is classified:

| Category | Count | Where / why |
|---|---:|---|
| Production issuer | 1 | `bot/keyboards.py` — `txt:{refs('txt')}` |
| Production compatibility fallback | 1 | `bot/keyboards.py` — `txt:{conversation_id}` only when `refs=None` |
| Size-guard metadata | 1 | `bot/keyboards.py` — `"txt:{id}"` shape |
| Handler documentation | 1 | `bot/handlers.py` — docstring |
| Handler registration | 1 | `bot/app.py` — `pattern=r"^txt:"` |
| Test helper | 2 | `tests/cb_refs.py` — docstring and `txt_payload` |
| Builder `refs=None` assertions | 6 | `test_reply_txt_file_button.py` (4), `test_automatic_prompt_routing.py` (1), `test_remove_chat_forwarding_and_cancel.py` (1) |
| Issued-ref assertions | 12 | `test_reply_txt_file_button.py` (4), `test_keyboards.py` (8) |
| Intentional negative assertions/tests | 7 | raw `txt:A` fail-closed, missing, wrong-scope, invalid, and capacity omissions |
| Runtime markers / prefix expanders | 13 | `test_manual_polling...` (3), `test_sw04...` (2), `test_wp03...` (8) |
| Documentation / registration assertions | 2 | `test_reply_txt_file_button.py` docstring and pattern check |

No raw TXT fixture reaches `send_reply_txt` except the intentional missing/raw/wrong-scope
negative tests, which prove fail-closed behavior. Markers such as `"txt:c1"` and `"txt:A"`
are expanded to real runtime refs before dispatch.

## 3. Changed files

| File | Change |
|---|---|
| `bot/keyboards.py` | TXT callback issued through `refs("txt")`; capacity exhaustion omits only the TXT button; Mini App copy button is preserved; raw fallback only when `refs=None`. |
| `bot/handlers.py` | `send_reply_txt` consumes `txt:{ref}` before authorization, exchange retrieval, or document send; uses `ref["conversation_id"]`. |
| `bot/refresh.py` | Adds `txt` to rotating-reference fingerprint normalization. |
| `tests/cb_refs.py` | Adds `txt_payload(db, cid, tg, now=...)` backed by `Database.issue_callback_ref`. |
| `tests/test_keyboards.py` | TXT issuance/capacity/byte-limit assertions; updates existing ref-issuance expectations to include TXT. |
| `tests/test_cb_refs_helper.py` | Proves `txt_payload` binds `txt` scope, owner, conversation, and stays within 64 bytes. |
| `tests/test_automatic_conversation_refresh.py` | Expects TXT refs in refresh keyboards (4 short-reply, 5 cut-reply) and normalizes Full+TXT fingerprints. |
| `tests/test_reply_txt_file_button.py` | Migrates executable fixtures to `_txt(ctx)`; adds missing/expired/replay/RACED/owner/scope/raw/wrong-conversation/no-upstream tests; static proof all production builder calls pass `refs`. |
| `tests/test_manual_polling_handler_outcome_coverage.py` | Expands TXT markers through `txt_payload`. |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | Expands TXT marker through `txt_payload`. |
| `tests/test_wp03_handler_outcome_and_send_guards.py` | Expands TXT markers in both callback helpers through `txt_payload`. |
| `.agent/PROGRESS.md` | WP-2E audit, acceptance criteria, result, and evidence. |

## 4. Production flow and security properties

1. **Issuance:** `conversation_actions(..., refs=...)` calls `refs("txt")` only when
   `has_reply=True`. The resulting payload is `txt:<12-char-token>` (16 bytes). The button
   is omitted only on `CallbackRefCapacityExhausted`; unrelated buttons and the Mini App
   copy button remain, and no empty row is appended.
2. **Owner identity:** production issuance uses `update.effective_user.id` through
   `_ref_issuer(context, conversation_id, update.effective_user.id)`; refresh uses
   `target.telegram_id`. No `tg=42`, `update_id`, conversation ID, or test constant is used.
3. **Consumption order:** `send_reply_txt` does `_safe_answer` → `_allowed` →
   `_consume_ref(update, context, "txt")` → `conversation_id = ref["conversation_id"]` →
   `_authorized_conversation_status` → `_get_exchange` → `send_text_document`.
4. **Binding:** the database row binds `telegram_id`, `conversation_id`, and
   `action_scope='txt'`. The payload contains only the token; the caller cannot substitute
   a conversation ID.
5. **Transaction:** `_consume_ref` uses `BEGIN IMMEDIATE`,
   `consume_callback_ref_nocommit(..., now=time.time())`, then commit; any exception rolls
   back and re-raises. The single-use update is guarded by `consumed_at IS NULL`.
6. **Fail-closed outcomes:** `MISSING`, `EXPIRED`, `CONSUMED`, and `RACED` show the stale
   reference message and record `EXPLICITLY_IGNORED`; `OWNER` and `SCOPE` show
   «مش مسموح.» and record `_authorization_ignored`. No branch falls back to a raw
   conversation ID.
7. **No side effects on rejection:** tests assert `conv_calls == 0`, `exchange_calls == 0`,
   no document, and no consumption for owner/scope failures. Replay asserts exactly one
   document and one exchange.
8. **Refresh/fingerprint:** because TXT is emitted in refreshed keyboards, `txt:*` is
   normalized alongside the other rotating refs.
9. **Compatibility:** `refs=None` retains the legacy builder payload only for direct
   builder compatibility/tests. A static AST test proves every production call to
   `conversation_actions` in `bot/handlers.py` and `bot/refresh.py` passes `refs=`.

## 5. Verification evidence

Environment: Python 3.13.15, pytest 9.0.3. No network, Telegram, OpenHands, or Mini App
tests were used.

| Class | Command | Result |
|---|---|---|
| E3 | Focused TXT/preservation suite: 9 files including `test_reply_txt_file_button.py`, `test_keyboards.py`, `test_cb_refs_helper.py`, refresh, manual polling, SW04, WP03 | **282 passed** in 21.61s |
| E3 | Adjacent regression: `test_handlers.py`, status/cost, F1 tombstone, file routing, watch, watcher, file browser | **378 passed** in 37.78s |
| E4 | Full safe suite with coverage and exactly **20 `--ignore`** entries | **4350 passed, 0 failed, 0 skipped, 0 warnings** in 336.74s |
| E4 | `pytest --collect-only` with the same 20 ignores | **4350 tests collected** in 1.27s |
| E4 | Coverage (`COVERAGE_FILE=/tmp/wp2e/.coverage`) | **14,181 / 16,541 = 85.7324%** — informational, **NOT COMPARABLE** |
| E1 | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| E1 | `python tools/check_quality_gates.py` | G1–G7 PASS, `quality gates: OK`, exit 0 |
| E1 | `git diff --check` | exit 0 |
| E3 | `node --test tests/frontend/*.test.js` | **272 pass, 0 fail** |
| E1 | `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | High severity = 0; exit 0 |
| E1 | `pip_audit -r requirements-dev.txt` | No known vulnerabilities found; exit 0 |

The 20 safe-suite ignores were:

```
tests/_miniapp_helpers.py
tests/test_frontend_ops.py
tests/test_real_http_miniapp_download.py
tests/test_miniapp_api.py
tests/test_miniapp_attachment_download_mt2.py
tests/test_miniapp_config.py
tests/test_miniapp_cost.py
tests/test_miniapp_creation_jobs.py
tests/test_miniapp_features.py
tests/test_miniapp_files.py
tests/test_miniapp_full_reply.py
tests/test_miniapp_http_journeys.py
tests/test_miniapp_inbox.py
tests/test_miniapp_inbox_manage.py
tests/test_miniapp_initdata.py
tests/test_miniapp_integration.py
tests/test_miniapp_operations.py
tests/test_miniapp_ratelimit.py
tests/test_miniapp_reconcile.py
tests/test_miniapp_session_persistence.py
```

The coverage figure is not a ratchet claim: Mini App/web tests are excluded and the tree
changed. The repository ratchet is measured in CI against a pinned SHA.

## 6. Regression and preservation

- Status, Cost, Copy, Full: full safe suite green; focused adjacent subset 378 passed.
- Watch and Files: included in the adjacent subset and full suite.
- `refs=None` builder behavior remains covered by legacy assertions; production calls are
  proven to pass `refs=`.
- No Mini App source or test was modified. `node --test` was run separately, as required.
- `.coverage`, `coverage.json`, `.pytest_cache`, `.venv`, and all pre-existing untracked
  reports were preserved. No cleaning, reset, or staging was performed.

## 7. Final Git state

| Item | Value |
|---|---|
| Branch | `openhands-workspace-W5myGSFrpne5YO2xFy4vF` |
| HEAD | `222bd46cb0388ec0f3b4cd6997d8314ab6b17c98` |
| Staged | 0 |
| Modified | 24 (cumulative WP-2A/B/C/D/E) |
| Untracked | 4 (WP-2A, WP-2C, WP-2D, WP-2E reports) |
| Deleted | 0 |
| Ignored | 11 |
| `git diff --shortstat` | `24 files changed, 1626 insertions(+), 157 deletions(-)` cumulative |
| Commits | none |

## 8. Not verified / limitations

- **E5 CI:** not run; no commit or push.
- **E6 independent review:** `INDEPENDENT_REVIEW_BLOCKED` — no separate identity/reviewer.
  Self-review is not independent review.
- **E7 owner acceptance:** not requested.
- **E8 publication:** 0.
- **Python 3.11:** unavailable; only Python 3.13.15 measured.
- **Live Telegram/OpenHands:** not exercised.
- **Coverage ratchet:** not claimed; excluded Mini App tests and changed source make the
  local percentage non-comparable.
- **WP-2 aggregate:** remains incomplete until the tranche evidence is accepted as a whole.

## 9. Assumptions and decisions

1. TXT is emitted whenever `has_reply=True`, including refresh; therefore `txt` was added
   to fingerprint normalization.
2. `refs=None` is retained only for builder compatibility and direct builder tests; all
   production callsites pass an issuer.
3. Capacity exhaustion omits only the TXT action; the Mini App copy button remains when
   present.
4. Invalid TXT refs reuse the established stale/denial copy rather than introducing new
   user-facing wording.
5. Test markers are expanded at execution time through `Database.issue_callback_ref`;
   no DB writes happen at import/collection.
6. No schema, token format, TTL, capacity, configuration, dependency, or DB-ownership
   change was made.

## 10. Report path and SHA-256

- Path: `docs/reviews/OHB2-PHASE1-DEF010-WP2E-TXT-REF-ISSUANCE-AND-MIGRATION-20261202.md`
- SHA-256: computed after writing this file and recorded in the delivery message.

## 11. Suggested next step

Run Phase 2 independent review against a pinned SHA, then commit/push/CI only if the owner
explicitly authorizes publication. Do not start another tranche automatically.
