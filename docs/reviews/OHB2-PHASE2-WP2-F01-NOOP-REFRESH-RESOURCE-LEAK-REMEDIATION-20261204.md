# OHB2 Phase 2 WP-2 F-01 — No-op Refresh Resource Leak Remediation

- Task ID: `OHB2-PHASE2-WP2-F01-NOOP-REFRESH-RESOURCE-LEAK-REMEDIATION`
- Date: 2026-12-04
- Status: `DONE_LOCAL`
- WP-2 aggregate: **OPEN**
- Scope: local implementation, focused tests, full safe local suite, and this evidence report.
- Not included: E6 independent review, E7 owner acceptance, E8 publication, CI, or any Git publication.

## 1. Baseline and final Git state

### Baseline

- Repository: `/workspace/project/OpenHandBot`
- Branch: `main`
- HEAD: `dc894e7417b4aec5708bac685f8eaa80ae3c2e23`
- Tree: `bf6c750679eaf5f4d6d30f6da324da0648251cf7`
- Staged / modified / untracked / deleted: `0 / 0 / 0 / 0`
- Python: `3.13.15`
- Read: `AGENTS.md` and `docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md`

### Final

- Branch remains `main`.
- HEAD and tree remain unchanged; no commit was created.
- Staged: `0`
- Modified: `2` (`bot/refresh.py`, `tests/test_automatic_conversation_refresh.py`)
- Untracked: `1` (this report)
- Deleted: `0`
- No reset, clean, branch switch, checkout, staging, commit, or push was performed.

## 2. Changed files

| File | Change |
|---|---|
| `bot/refresh.py` | P-1 canonical preview issuer and pre-issuance fingerprint; P-2 locked real-ref issuance after final ownership and no-change re-check |
| `tests/test_automatic_conversation_refresh.py` | Nine focused regression tests for no-op, capacity, preview equivalence, stale target, and non-refresh ref issuance |
| `docs/reviews/OHB2-PHASE2-WP2-F01-NOOP-REFRESH-RESOURCE-LEAK-REMEDIATION-20261204.md` | This evidence report |

No Mini App code, Mini App tests, callback-ref schema, callback-ref helper, keyboard builder, handler, design spec, dependency, migration, or configuration file was changed.

## 3. Implementation

### P-1 — canonical preview before persistent issuance

`bot/refresh.py` now defines:

- `_REF_FAMILIES = ("status", "cost", "copy", "full", "txt")`
- `_preview_ref(scope) -> "*"`, a deterministic in-memory placeholder.

`_fingerprint_keyboard()` uses the shared `_REF_FAMILIES` list. Real references and the preview placeholder both normalize to `family:*`, so the preview fingerprint is identical to the real-ref fingerprint.

`ConversationRefreshService._refresh_leased()` now:

1. Builds a preview keyboard with `refs=_preview_ref`.
2. Computes `fingerprint = view_fingerprint(text, preview_markup)`.
3. Compares that fingerprint with the current recorded fingerprint.
4. On no-op, skips persistent issuance and skips Telegram editing; the previously delivered keyboard remains.
5. On change, enters the edit lock and only then issues real references.

The preview path performs no database calls and creates no `callback_refs` rows.

### P-2 — issue real refs only under the edit lock and current ownership

For a changed screen, refresh now:

1. Acquires `self._edits.lock(target.chat_id, target.message_id)`.
2. Rechecks `_is_current(target)`.
3. Re-reads the current `ConversationView`.
4. Rechecks the current `last_fingerprint` under the lock.
5. Only then calls `conversation_actions(..., refs=self._ref_issuer(target))`.
6. Computes the actual fingerprint from the real keyboard.
7. Edits only if the actual fingerprint still differs from the current row.

A stale or superseded target therefore cannot create persistent refs. A concurrent render that already recorded the same fingerprint also prevents duplicate issuance and editing.

### Behavior preservation

- Opaque references and payload formats are unchanged.
- Owner/conversation/scope binding is unchanged.
- TTL `1800` seconds, capacity `5000`, token format, schema, and transaction ownership are unchanged.
- Single-use atomic consumption and all fail-closed outcomes are unchanged.
- `CallbackRefCapacityExhausted` handling remains per-button in the keyboard builder.
- No raw conversation-ID fallback was added.
- No retry/pending-keyboard cache or new state was added.

## 4. Evidence

### 4.1 Focused refresh suite

Command:

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_automatic_conversation_refresh.py
```

Result: **31 passed in 3.25s**, exit 0.

New tests:

| Test | Verified behavior |
|---|---|
| `test_unchanged_refresh_issues_no_new_refs` | First refresh 4 refs/1 edit; four repeated no-ops keep 4 refs, 1 edit, and the same delivered tokens |
| `test_unchanged_cut_reply_refresh_keeps_full_and_ref_count` | 5 refs remain 5; `full` remains present |
| `test_unchanged_no_reply_refresh_keeps_status_cost_refs` | 2 refs remain 2; only `status`/`cost` |
| `test_changed_refresh_issues_and_delivers_fresh_refs` | Change: 4 → 8 refs, 2 edits, fresh disjoint tokens; following no-op stays 8/2 |
| `test_noop_refresh_at_capacity_preserves_existing_keyboard` | At capacity: no new refs, no edit, existing four families remain |
| `test_changed_refresh_at_capacity_omits_refs_and_edits` | At capacity: changed content omits ref buttons and performs the edit |
| `test_preview_fingerprint_matches_real_refs_for_all_families` | Preview == real-ref fingerprint for status/cost/copy/full/txt combinations |
| `test_stale_target_issues_no_persistent_refs` | Superseded target creates 0 refs and 0 edits |
| `test_non_refresh_keyboard_helper_still_issues_refs` | Non-refresh helper still creates 4 bound refs |

### 4.2 Exact production capacity probe

An isolated SQLite probe used the real `MAX_ROWS=5000`, `TTL_SECONDS=1800`, and fake Telegram/OpenHands clients.

Observed:

```text
after_first_refresh refs=4 edits=1 families=['copy', 'txt', 'status', 'cost']
after_direct_fill refs=5000 edits=1
after_noop_at_cap refs=5000 edits=1 families=['copy', 'txt', 'status', 'cost']
after_changed_at_cap refs=5000 edits=2 families=[]
max_rows=5000 ttl_seconds=1800
```

The direct fill reached the exact production cap without performing 1,250 refreshes. The subsequent no-op preserved the keyboard and made no edit. The changed refresh retained fail-closed behavior: all four affected reference buttons were omitted and the message was edited.

### 4.3 Original F-01 reproduction after remediation

The diagnostic probe that previously produced `4 → 8 → 12 → 16 → 20` now produces:

```text
refresh_1: refs=4 edits=1
refresh_2: refs=4 edits=1
refresh_3: refs=4 edits=1
refresh_4: refs=4 edits=1
refresh_5: refs=4 edits=1
after_content_change: refs=8 edits=2
after_change_noop: refs=8 edits=2
```

Cut-reply remains `5` on no-op; no-reply remains `2` on no-op. No unused tokens are created by the no-op path.

### 4.4 Focused callback-ref and explicit-open tests

Command:

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_callback_refs.py tests/test_cb_refs_helper.py \
  tests/test_handlers.py::test_open_shows_last_prompt_and_agent_reply \
  tests/test_handlers.py::test_open_long_reply_offers_full_button
```

Result: **40 passed in 3.86s**, exit 0.

### 4.5 Full safe Python suite

Command used the documented 20 Mini App `--ignore` entries:

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  --ignore=tests/_miniapp_helpers.py \
  --ignore=tests/test_frontend_ops.py \
  --ignore=tests/test_real_http_miniapp_download.py \
  --ignore=tests/test_miniapp_api.py \
  --ignore=tests/test_miniapp_attachment_download_mt2.py \
  --ignore=tests/test_miniapp_config.py \
  --ignore=tests/test_miniapp_cost.py \
  --ignore=tests/test_miniapp_creation_jobs.py \
  --ignore=tests/test_miniapp_features.py \
  --ignore=tests/test_miniapp_files.py \
  --ignore=tests/test_miniapp_full_reply.py \
  --ignore=tests/test_miniapp_http_journeys.py \
  --ignore=tests/test_miniapp_inbox.py \
  --ignore=tests/test_miniapp_inbox_manage.py \
  --ignore=tests/test_miniapp_initdata.py \
  --ignore=tests/test_miniapp_integration.py \
  --ignore=tests/test_miniapp_operations.py \
  --ignore=tests/test_miniapp_ratelimit.py \
  --ignore=tests/test_miniapp_reconcile.py \
  --ignore=tests/test_miniapp_session_persistence.py
```

Result: **4359 passed in 359.34s**, exit 0. No failed, skipped, or errored tests. No Mini App tests were run or modified.

Frontend tests were also run read-only:

```sh
node --test tests/frontend/*.test.js
```

Result: **272 passed, 0 failed**, exit 0.

### 4.6 Static checks and quality gates

| Check | Result |
|---|---|
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| `python3 tools/check_quality_gates.py` | G1–G7 PASS, `quality gates: OK`, exit 0 |
| `git diff --check` | exit 0 |

## 5. Required behavior matrix

| Requirement | Evidence | Status |
|---|---|---|
| No-op with reply keeps 4 refs and 1 edit | `test_unchanged_refresh_issues_no_new_refs` | PASS |
| No-op with cut reply keeps 5 refs and `full` | `test_unchanged_cut_reply_refresh_keeps_full_and_ref_count` | PASS |
| No-reply no-op keeps 2 refs | `test_unchanged_no_reply_refresh_keeps_status_cost_refs` | PASS |
| Changed content issues/delivers fresh refs | `test_changed_refresh_issues_and_delivers_fresh_refs` | PASS |
| No-op after change issues none | same test, final assertion | PASS |
| No-op at full capacity: no refs, no edit, no button removal | focused test + exact 5000 probe | PASS |
| Changed at full capacity: fail-closed omission + edit | focused test + exact 5000 probe | PASS |
| Preview fingerprint equals real refs for all five families | `test_preview_fingerprint_matches_real_refs_for_all_families` | PASS |
| Stale target creates no persistent refs | `test_stale_target_issues_no_persistent_refs` | PASS |
| Explicit open/non-refresh still issues refs | `test_non_refresh_keyboard_helper_still_issues_refs`; existing open tests | PASS |
| Existing refresh ref tests remain passing | full suite; focused 31 | PASS |

## 6. Limitations and unverified checks

- **Retry amplification is not fixed.** A transient Telegram edit failure after real ref issuance can still cause another issuance on the next retry. This was explicitly excluded from this task; no pending-keyboard cache or new state was added.
- **No CI (E5) was run.** The full safe suite was local only.
- **No coverage ratchet claim.** Coverage was not measured in this task.
- **No E6 independent review, E7 owner acceptance, or E8 publication.** WP-2 aggregate remains OPEN.
- **No live Telegram/OpenHands calls, production database access, deployment, release, or network publication.**
- **Capacity tests:** focused regression uses a test-only cap of 8 for speed; the exact 5000-row probe separately confirms production-cap behavior. The production `MAX_ROWS` and TTL values were not changed.
- **No periodic cleanup change:** the existing startup/insert-path cleanup behavior is unchanged.

## 7. Safety and publication

- No Git staging, commit, push, branch publication, PR, merge, release, deploy, or CI trigger.
- No production service restart or live integration call.
- No secrets or production data accessed.
- No Mini App source or tests modified.
- No design spec, schema, migration, TTL, capacity, token format, or callback-ref helper changed.
- Pre-existing ignored artifacts (`.coverage`, `.pytest_cache/`, `.venv/`, `__pycache__/`, `coverage.json`) were left in place.

## 8. Final verdict

**`DONE_LOCAL`**

F-01 P-1 and P-2 are implemented and locally verified. The WP-2 aggregate remains **OPEN**; this task does not approve E6, E7, E8, or Git publication.
