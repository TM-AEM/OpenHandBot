# OHB2 Phase 2 WP-2 F-01 — Partial-Capacity No-Op and Ref-Leak Remediation

- Task ID: `OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-NOOP-AND-REF-LEAK-REMEDIATION`
- Date: 2026-12-06
- Status: `DONE_LOCAL` for implementation, tests and this report; the mandatory Notion tracker update could not be performed in this environment (see §12).
- WP-2 aggregate: **OPEN**
- Scope: local implementation and testing only. No staging, commit, push, PR, CI, deploy, or production operation.

## 1. Baseline

| Field | Value |
|---|---|
| Repository | `/workspace/OpenHandBot` |
| Remote | `https://github.com/TM-AEM/OpenHandBot.git` |
| Branch | `main` |
| HEAD | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| `origin/main` | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| Working tree | clean — staged 0, modified 0, untracked 0, deleted 0 |
| Python | 3.11.1 (`.venv`), pytest 9.0.3 |

Baseline file hashes:

| File | SHA-256 |
|---|---|
| `bot/refresh.py` | `a692b36fd09ac603df511edadd04a8a751d126660ebfdf31f5dda735000c0de4` |
| `bot/keyboards.py` | `98de5e93d67e1f492377ba503cb347b1ea51de1947e56dec449a37bb76593a13` |
| `bot/callback_refs.py` | `6a7fd131aa524af5c197d80644ceefc7bc3dc661a7abf196eda8e72ae1387929` |
| `bot/db.py` | `3a66bcd2e3176955362bd88d35a0c0e026b7564dc50d289beea9a1b9fed458d0` |
| `tests/test_automatic_conversation_refresh.py` | `70bad808e94e1236ea07398e30f13b1acb4660a7e6dc0bd6ef8dfa04c1685e23` |
| F-01 remediation report (previous) | `9b6a166dfb7f77da8e3ae37fe1ee9414bdc5f60a0270aea3df90e206c36f6bc4` |

The baseline contains the reviewed F-01 implementation exactly; nothing unexpected was present.

## 2. Root cause

### 2.1 M-01 — a no-op edit after a capacity-degraded render

`last_fingerprint` was computed from the **real** keyboard (`bot/refresh.py:440` before this change), and the real keyboard is capacity-dependent: `conversation_actions` catches `CallbackRefCapacityExhausted` per button and omits only the affected family (`bot/keyboards.py:248-249, 259-260, 273-274, 291-292, 304-305`).

The preview keyboard, by contrast, always contains every family because `preview_ref` never raises. So when a render at partial capacity delivered a subset and recorded that subset as `last_fingerprint`, the next refresh computed a **full** preview digest that no longer matched the stored one. The no-op therefore entered the edit path; the real render then produced a different subset again (usually fewer or zero buttons), which also failed the second comparison, so `_edit` ran and removed buttons that were still backed by valid references.

This is a state-modelling defect, not a capacity defect: the persisted digest described an accidental rendering outcome instead of the screen's content.

### 2.2 L-01 — refs issued then discarded

The same block issued real references and only afterwards compared the freshly rendered digest with the stored one (`bot/refresh.py:440-445` before this change). When the comparison matched, the edit was skipped and the just-issued tokens were stranded. Issuing and deciding were interleaved in the wrong order.

### 2.3 L-02 — duplicated family list

`_REF_FAMILIES` in `bot/refresh.py` duplicated the five literals hard-coded in `bot/keyboards.py`. Adding a family to the builder without updating the tuple would silently disable normalization for that family, and the no-op guard would then issue refs and edit on every cycle.

## 3. Implementation

### 3.1 Canonical, capacity-independent fingerprint

The persisted digest is now the **canonical** digest: the rendered text plus the keyboard shape a full-capacity render would produce, computed from a preview render (`refs=kb.preview_ref`) that never touches the database.

- `bot/refresh.py` computes `fingerprint = view_fingerprint(text, preview_markup)` once, before the lock, and never recomputes it from the capacity-affected real markup.
- The same canonical value is what `_finish()` persists.
- `ConversationRefreshService.record_view()` accepts an optional `fingerprint`; when a caller can render a preview it passes the canonical digest, so an explicit open performed under capacity pressure is not mistaken for changed content by the first refresh.
- `bot/handlers.py` computes that digest in `_conversation_preview_fingerprint()` and forwards it through `_register_conversation_view()`.

Because the digest no longer encodes which families happened to succeed, a no-op is a no-op regardless of capacity: it takes no lock, issues no refs, performs no edit, and leaves the delivered keyboard untouched.

### 3.2 Issue only when the edit will happen

The post-render comparison was removed. The decision to edit is made **before** issuance, under the lock, against the canonical digest and the freshly re-read row. Once references are issued the edit is unconditional, so no later check can skip delivery and strand tokens.

Ordering is unchanged and still enforced: edit lock → `_is_current()` → fresh row read → canonical comparison → real ref issuance → edit.

### 3.3 Single family source

`REF_FAMILIES` now lives in `bot/keyboards.py` and is the only definition; `bot/refresh.py` imports it through the existing `kb` module for normalization. `preview_ref` moved next to it. A new invariant test renders a fully-featured keyboard and asserts the produced families equal `REF_FAMILIES`, and asserts that `bot.refresh` no longer carries a private duplicate.

### 3.4 Security contract

Unchanged and re-verified:

- tokens remain opaque, 12 characters, TTL 1800 s, capacity 5000, `family:<token>` payloads;
- owner, conversation and scope binding unchanged (`_ref_issuer` still binds `target.telegram_id` / `target.conversation_id`);
- single-use atomic consumption and every fail-closed denial path untouched;
- refs are still issued only under the edit lock, after `_is_current()` and a fresh row read;
- the preview placeholder `"*"` is never persisted and never sent to Telegram — it exists only inside `view_fingerprint`;
- no schema, dependency, configuration, TTL, capacity or token-format change.

## 4. Files changed

| File | Change |
|---|---|
| `bot/refresh.py` | canonical fingerprint persistence; issuance strictly before an unconditional edit; `record_view(fingerprint=...)`; consumes `kb.REF_FAMILIES` / `kb.preview_ref` |
| `bot/keyboards.py` | authoritative `REF_FAMILIES`; public `preview_ref` |
| `bot/handlers.py` | `_conversation_preview_fingerprint()`; canonical digest passed to `record_view` on explicit open |
| `tests/test_automatic_conversation_refresh.py` | 11 new regression tests |
| `docs/reviews/OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-NOOP-AND-REF-LEAK-REMEDIATION.md` | this report |

No Mini App, frontend, schema, dependency or configuration file was touched.

## 5. Capacity-boundary evidence

Probes run outside the repository against the real service, fakes, and a temporary SQLite database.

### 5.1 M-01 at the production cap (5,000)

Before (baseline `4ddcc5c7`):

```text
first:                    refs=4    edits=1  families=['copy','cost','status','txt']
filled:                   refs=4998 (cap-2)
content change at cap-2:  refs=5000 edits=2  families=['copy','txt']
NO-OP at cap:             refs=5000 (delta 0) edits=3 (delta 1) families=[]
```

After:

```text
first:                    refs=4    edits=1  families=['copy','cost','status','txt']
filled:                   refs=4998 (cap-2)
content change at cap-2:  refs=5000 edits=2  families=['copy','txt']
NO-OP at cap:             refs=5000 (delta 0) edits=2 (delta 0) families=['copy','txt']
```

The no-op no longer edits and the delivered buttons survive.

### 5.2 L-01 at a reduced cap (12, test-only)

Before:

```text
after content change: refs=12 edits=2 families=['copy','txt']
freed 2 slots:        refs=10
NO-OP at cap:         refs=12 (delta 2) edits=2 (delta 0) families=['copy','txt']
```

After:

```text
after content change: refs=12 edits=2 families=['copy','txt']
freed 2 slots:        refs=10
NO-OP at cap:         refs=10 (delta 0) edits=2 (delta 0) families=['copy','txt']
```

No references are issued when no edit occurs.

## 6. Regression tests

Added to `tests/test_automatic_conversation_refresh.py`:

| Test | Scenario | Assertions |
|---|---|---|
| `test_noop_at_full_capacity_issues_nothing_and_keeps_keyboard` | no-op, full capacity | refs 4→4, edits 1→1, identical delivered callbacks |
| `test_noop_after_partial_capacity_render_keeps_delivered_keyboard` | change at cap-2, then 3 no-ops | refs 8→8, edits 2→2, delivered families stay `[copy, txt]` |
| `test_noop_after_zero_capacity_render_keeps_keyboard` | change at cap, then 2 no-ops | refs 8→8, edits 2→2, families stay `[]` |
| `test_change_at_partial_capacity_delivers_only_issuable_families` | change at cap-2 | delivered `[copy, txt]`, each token resolves to owner+conversation |
| `test_change_at_full_capacity_stays_fail_closed` | change at cap | zero new refs, edit performed, families `[]` |
| `test_partial_capacity_variants_keep_fail_closed_shape` | reply / cut-reply / no-reply | `[copy, txt]` / `[copy, full]` / `[cost]`, then stable no-op |
| `test_concurrent_finish_before_lock_issues_no_refs_and_no_edit` | concurrent render records the canonical digest while waiting for the lock | 0 refs, 0 edits |
| `test_open_at_partial_capacity_is_not_rewritten_by_first_refresh` | open at cap-2 with canonical digest | first refresh 0 refs, 0 edits |
| `test_open_without_canonical_fingerprint_would_rewrite` | negative control | without the canonical digest the partial open **is** rewritten (1 edit) |
| `test_open_at_partial_capacity_stores_capacity_independent_fingerprint` | full handler path via `h.open_conversation` | stored digest ≠ partial-markup digest; first refresh 0 refs, 0 edits |
| `test_ref_family_definition_is_single_source_of_truth` | L-02 invariant | builder families == `REF_FAMILIES`; no `_REF_FAMILIES` in refresh |

## 7. Test results

| Command (abridged) | Exit | Result |
|---|---|---|
| `pytest -q tests/test_automatic_conversation_refresh.py` | 0 | **42 passed** in 20.57 s |
| `pytest -q tests/test_callback_refs.py tests/test_cb_refs_helper.py` + 2 open tests | 0 | **40 passed** in 11.41 s |
| `pytest -q tests/test_automatic_refresh_r01_r04_remediation.py tests/test_automatic_conversation_refresh_remediation.py tests/test_keyboards.py` | 0 | **85 passed** in 16.21 s |
| `pytest -q tests/test_handlers.py` | 0 | **118 passed** in 38.19 s |
| Broad safe suite with the 20 Mini App ignores | 1 | **4368 passed, 1 failed, 1 skipped** in 1045.87 s |
| Failing test with `GIT_CONFIG_GLOBAL=/dev/null` | 0 | **1 passed** |
| `python -m pyflakes bot/ tests/ main.py` | 0 | clean |
| `git diff --check` | 0 | clean |
| `python tools/check_quality_gates.py` | 0 | G1–G7 PASS, `quality gates: OK` |

The single broad-suite failure is the known environmental one: `tests/test_autopush_security.py::test_credential_not_written_to_git_config` asserts that no Git credential helper is configured, while this sandbox sets `credential.helper=/usr/local/system/bin/git-credential-helper` in `/root/.gitconfig`. It passes with `GIT_CONFIG_GLOBAL=/dev/null`. The single skip is `tests/test_reaper_thread_affinity.py:183` (running as root makes `EACCES` unreachable).

Environment-corrected broad result: **4369 passed, 1 skipped, 0 failed** (4370 collected).

**Exclusions:** the 20 Mini App modules listed in the command were excluded, matching the established methodology. Frontend `node --test` was not run (no frontend change). No full-suite claim is made for the repository as a whole.

## 8. Limitations and deferred findings

1. **Retry amplification is not fixed.** If a Telegram edit fails transiently after refs were issued, those rows remain until their TTL (1800 s) and the retry issues new ones. `issue_callback_ref` commits per token, so there is no transaction spanning the keyboard render; the orphaned rows are bounded by the five families per failed attempt. This was explicitly out of scope and is unchanged.
2. **Buttons are not restored by a no-op.** After a capacity-degraded delivery, freeing capacity does not bring the missing buttons back on a later no-op, because a no-op must not edit. They return on the next genuine content change or when the user reopens the view. This is the deliberate trade-off required by the acceptance criterion.
3. **`_edit` treats Telegram "message is not modified" as success.** In that path refs would be issued without a delivery. It is unreachable in practice: a canonical change implies either different text or a different button shape, both of which Telegram treats as modified. Recorded as a theoretical residual.
4. **Post-TTL expiry on static views** remains: refs are not rotated by no-ops, so buttons expire after 30 minutes until content changes. Pre-existing, unchanged.
5. **No live Telegram/OpenHands verification** and no Mini App testing.

## 9. Status

| Finding | Status |
|---|---|
| **M-01** (no-op edit / button loss at partial capacity) | **FIXED** — canonical digest persisted by refresh and by explicit open; verified at the 5,000-row cap and by regression tests |
| **L-01** (refs issued without delivery) | **FIXED** for the no-op path — issuance now precedes an unconditional edit; residual retry/TTL case documented in §8.1 |
| **L-02** (duplicated family list) | **FIXED** — single `REF_FAMILIES` in `bot/keyboards.py` plus an invariant test |

## 10. Git and publication

- Implementation is **local only**; nothing was staged, committed, pushed, or published.
- No branch, remote, CI, deployment, or production operation was performed.
- Unrelated work and untracked files were preserved.

## 11. Remaining requirements

- E5 (CI) not run.
- E6 independent review of this remediation not performed.
- E7 owner acceptance not granted.
- E8 publication not authorized.
- WP-2 aggregate remains **OPEN**.

## 12. Tracker update

The task requires updating the existing Notion page «قائمة». No Notion connector, MCP
server, or browser-automation tool is available in this workspace, and the connected
library service returned `execute_error: library service returned an invalid response`
on two attempts. The tracker update and its read-back were therefore **not performed**;
this is recorded as an open item for the owner, not as a completed step.
