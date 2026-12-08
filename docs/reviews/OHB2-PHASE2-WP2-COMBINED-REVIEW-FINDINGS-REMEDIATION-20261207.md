# OHB2 — WP-2: Remediation of Combined-Review Findings R-01…R-07

**Task ID:** `OHB2-PHASE2-WP2-COMBINED-REVIEW-FINDINGS-REMEDIATION`
**Date:** 2026-12-07
**Verdict:** **`DONE_LOCAL`**
**WP-2 aggregate:** **OPEN** (unchanged)

This is a **local** implementation and evidence report. It is **not** owner acceptance,
formal E6 review, CI completion, or publication. No commit, push, branch, PR, merge, CI
run, deployment, or publication was performed.

---

## 1. Baseline and final identity

| Item | Value |
|---|---|
| Repository | `/workspace/OpenHandBot` |
| Branch | `main` |
| HEAD (start **and** end) | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| Upstream | `origin/main` |
| Staged (start and end) | **0** |
| Deleted (start and end) | **0** |

The starting tree matched the review's expected inventory exactly: **5 modified,
4 untracked, 0 staged, 0 deleted**. Identity references were verified before any edit:

| Reference | Expected | Measured | Match |
|---|---|---|---|
| Review report `…COMBINED-DELTA-INDEPENDENT-REVIEW-20261207.md` | `687c5c6a…8ce6bb` | `687c5c6a39b1d0fd24825056dcfac971368c14c7bfeb8b79d25adf84608ce6bb` | ✅ |
| `…F01-N01-N04-N05-REMEDIATION-20261207.md` | `700bc127…973572` | `700bc12766feac972281b0c3abf3bcc4675034bc8e41ceb8461beaca29973572` | ✅ |
| `…FLAKY-TXT-REF-TEST-FIX-20261207.md` | `1479d1dc…651b3a` | `1479d1dcf8711ac695c60f1ec6a4e98d2c6716c412d5aaa01bd29374fc651b3a` | ✅ |
| `bot/db.py` | `b04cab17…c99f5a9` | unchanged | ✅ |
| `bot/handlers.py` | `52dd4325…fefaea` | unchanged | ✅ |
| `bot/keyboards.py` | `ad891b05…239f2` | unchanged | ✅ |
| `bot/refresh.py` | `400ac42b…66bfa6e` | unchanged | ✅ |
| `tests/test_automatic_conversation_refresh.py` | `9e7e80d3…4c6393f` | unchanged | ✅ |
| `tests/test_reply_txt_file_button.py` | `e5cc16bd…5425aed973` | unchanged | ✅ |

### 1.1 Final working-tree inventory

**6 modified, 5 untracked, 0 staged, 0 deleted.**

| File | State | SHA-256 (final) |
|---|---|---|
| `bot/db.py` | modified (**untouched by this task**) | `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` |
| `bot/handlers.py` | modified | `4fe59354b1531c3434753dce8859c6baba09afe75dfb9c4ad289e17f5f2ab00e` |
| `bot/keyboards.py` | modified | `14c5279800f904be80d91c45e01a6376322ddfad91df673bff8eb55687298f25` |
| `bot/refresh.py` | modified | `61bbc301f82229d8ba91e1df5130dc80bdaf7a1a0a10d6dfead6fd362693a1b7` |
| `tests/test_automatic_conversation_refresh.py` | modified | `291eb4aed16b4636a5e8ea01aa01c38dd32ece51f16f7941f44b639dde314dbb` |
| `tests/test_reply_txt_file_button.py` | modified | `4d1c4734c1ce8138fb5235f01d4d62add8411aede165a8dea8ea02260fe0fcc5` |
| `tests/test_callback_ref_retraction_handlers.py` | untracked (**new**) | `0cb8c06f77c6e4952d45ac7b20c1baea9e480ec3bf84fb5006f958c53a093083` |
| `docs/reviews/…F01-N01-N04-N05-REMEDIATION-20261207.md` | untracked (**updated**, §4.7.1) | `b345b7cb59c3096802a26ad20dcdef89bd26e76e5d41c4ae61427fe0ea9e46ca` |
| `docs/reviews/…FLAKY-TXT-REF-TEST-FIX-20261207.md` | untracked (preserved) | `1479d1dc…651b3a` |
| `docs/reviews/…PARTIAL-CAPACITY-INDEPENDENT-REVIEW-20261207.md` | untracked (preserved) | `eea24734…020dd7` |
| `docs/reviews/…NOOP-AND-REF-LEAK-REMEDIATION.md` | untracked (preserved) | `5f137e4a…d6e9dda3` |
| `docs/reviews/…COMBINED-REVIEW-FINDINGS-REMEDIATION-20261207.md` | untracked (**new**) | recorded in the delivery message |

Delta since the reviewed baseline (cumulative, including the pre-existing F-01 work):
`bot/db.py` +39/−0 · `bot/handlers.py` +164/−33 · `bot/keyboards.py` +46/−1 ·
`bot/refresh.py` +150/−39 · `tests/test_automatic_conversation_refresh.py` +1193/−3 ·
`tests/test_reply_txt_file_button.py` +154/−9 · one new test module (untracked).

`bot/db.py` was **not** modified by this task — its `discard_callback_ref` was already
present from the prior N-05 work and is now reused by the handler paths.

---

## 2. Finding-by-finding remediation

### R-01 — Long-ID fingerprint divergence — **FIXED**

**Defect.** `_open_conversation_view` appended the F-05 long-ID note to the message text;
`refresh` did not. For conversation IDs ≥ 55 chars (measured boundary of
`kb.conversation_callbacks_fit`) the content digests differed, so an **unchanged** refresh
edited the message and deleted the 298-char note.

**Fix — single source of truth for the view text.**
`bot/keyboards.py` gains `conversation_view_text(conv, user_text, reply, *,
conversation_id, mini_app_available)`; it calls `messages.format_conversation_view` and
appends the long-ID note exactly when the callbacks do not fit. Both paths now call it:

- `bot/handlers.py` `_open_conversation_view` → `kb.conversation_view_text(...)`
  (replacing `format_conversation_view(...)` + `text += _long_id_note(...)`).
- `bot/refresh.py` `_refresh_leased` → `kb.conversation_view_text(...)`.

`bot/keyboards.py` was chosen deliberately: it already imports `messages`, owns both
`conversation_callbacks_fit` and `long_id_fallback_text`, and is imported by both
`handlers` and `refresh` — so there is no import cycle and no duplicated text logic.
`_long_id_note` is retained for the file-browser screens that also use it.

Fingerprint checks were **not** disabled and no update path was suppressed.

**Regression tests** (`tests/test_automatic_conversation_refresh.py`, 6 tests) drive the
**real** handler and the **real** refresh service against one shared database, with the
production `files_cb_factory` wiring from `bot/app.py` mirrored via a shared
`BrowserCache`:

| Test | Asserts |
|---|---|
| `test_r01_short_id_open_and_refresh_text_are_identical` | delivered text identical for a 32-char id; no note |
| `test_r01_long_id_open_and_refresh_text_are_identical` | delivered text identical for a 64-char id; note present in both |
| `test_r01_open_and_refresh_fingerprints_match_for_long_id` | stored open digest == digest refresh recomputes |
| `test_r01_open_then_unchanged_refresh_performs_no_edit` | open → unchanged refresh ⇒ **0 edits** (short **and** long) |
| `test_r01_long_id_note_survives_refresh` | note still in the rendered body after refresh |
| `test_r01_genuine_content_change_still_updates` | real change ⇒ exactly 1 edit; note still present (long id) |

**Mutation evidence.** Reverting only the refresh side to `format_conversation_view`
(pre-R-01 behaviour) makes **4 of 6 fail**, including the no-edit and note-survival
assertions. Restored byte-for-byte.

**Also verified directly:** the pre-fix probe showed `open==refresh ? False` for a 64-char
id; after the fix the refresh text ends with the note and the note is no longer removed.

### R-02 — N-05 retraction coverage in handler paths — **FIXED**

**Defect.** Retraction existed only on the refresh path. Five handler issuance sites
(`_conversation_actions_or_files`, `_open_conversation_view`, `watch_conversation`,
`show_status`, `show_cost`) built keyboards and, on a local rendering failure, left the
issued refs live.

**Fix.** `bot/handlers.py` gains `_IssuedRefs` and the `_issued_refs(...)` context manager:

- `issue(scope)` records `(scope, token)` as each ref is created;
- `retract()` deletes **only those tokens**, via the existing scoped primitive
  `Database.discard_callback_ref` (token + owner + conversation + scope +
  `consumed_at IS NULL`, `True` only on a single row);
- the context manager retracts on **any** exception raised inside the block — including
  `CancelledError` — and does nothing on normal exit.

Every site was traced and converted so the block covers **only local work**, closing
**before** the Telegram call is awaited. In `watch_conversation`, `show_status` and
`show_cost` the markup was hoisted out of the call expression into the guarded block so
the boundary is explicit.

**Guarantee boundary (deliberately not widened).** A failure after the delivery call has
been awaited is treated as **ambiguous** and refs are retained until TTL — the request may
already have been accepted. No exactly-once claim is made. No DB transaction is held across
a network await; no broad deletion is introduced.

**Tests** — new module `tests/test_callback_ref_retraction_handlers.py`, **19 tests**,
all five sites, verifying **actual database rows**:

| Requirement | Tests |
|---|---|
| Failure before issuance → no refs | `test_r02_failure_before_issuance_creates_no_refs` |
| Partial issuance + render failure → only issued retracted | `test_r02_partial_issuance_retracts_only_created` (+ per-site render-failure tests) |
| Cancellation during local rendering → retracted | `test_r02_site_open_cancellation_before_delivery_retracts` |
| Failure before Telegram delivery → retracted | 5 × `…_render_failure_retracts` (actions_or_files, open, watch, status, cost) |
| Cancellation/ambiguity during network await → retained | `test_r02_site_open_ambiguous_delivery_retains_refs`, `…_watch_…`, `…_status_cost_…` |
| Telegram error, ambiguous → retained | same |
| Cannot affect another owner / conversation / scope / consumed token | `test_r02_retraction_never_touches_foreign_refs`, `test_r02_retraction_skips_consumed_token` |
| Success path unchanged | 5 × `…_success_keeps_refs` |

**Mutation evidence.** Replacing `_IssuedRefs.retract()` with `return 0` makes **8 tests
fail**, covering **all five** sites (plus the foreign-ref and partial-issuance tests).
Restored byte-for-byte.

**Documentation corrected.** The N-05 remediation report §4.7 previously stated the
guarantee without its scope. A new §4.7.1 records the exact per-path matrix (refresh vs
five handler sites), states that a failed Telegram delivery on handler paths is treated as
ambiguous and retained, and explicitly disclaims exactly-once. Report hash changed from
`700bc127…` to `b345b7cb…`; the earlier hash is recorded here so the change is traceable.

### R-03 — Incorrect type annotation — **FIXED**

`bot/refresh.py` now defines `IssuedRef = tuple[str, str]` and uses it for
`_ref_issuer(..., issued: list[IssuedRef] | None)`, `_retract_undelivered_refs(...,
issued: list[IssuedRef])` and the local `issued: list[IssuedRef] = []`. `bot/handlers.py`
imports the same alias for `_IssuedRefs.issued`, so one definition is shared. Annotation
now matches the runtime data. No runtime behaviour changed.

### R-04 — Incorrect probability formula — **FIXED**

`tests/test_reply_txt_file_button.py` docstring corrected from
`1-(61/64)**12 ≈ 17.27%` to `1-(63/64)**12 ≈ 17.22%`, with the measured 17.27 % kept
separately as the empirical figure.

Verified: `1-(63/64)**12 = 0.172197`; the old expression evaluates to `0.43792`, i.e. it
never described the stated rate. A repository-wide search for `61/64` now returns **no
occurrences**; the two evidence reports already stated `63/64` correctly. Production token
generation was not touched.

### R-05 — Missing capacity-return regression test — **FIXED**

`test_r05_capacity_return_alone_does_not_restore_buttons` proves the documented policy:
degraded delivery at `MAX_ROWS=8` (families `["copy","txt"]`) → all refs freed →
unchanged refresh ⇒ **0 edits, 0 new refs**, delivered keyboard preserved → then a genuine
content change restores the full family set. Product behaviour was **not** changed.

**Mutation evidence.** Disabling the no-op guard requires disabling **both** layers (the
outer `fingerprint != target.last_fingerprint` check and the inner
`current.last_fingerprint == fingerprint` check — the inner one is the effective guard).
With both disabled the test fails exactly at
`assert len(bot.edits) == edits_after_degraded, "capacity return caused an edit"`.
Restored byte-for-byte.

### R-06 — PEP 8 E301 — **FIXED**

The blank line before `def _defer` in `bot/refresh.py` is restored (two blank lines between
methods, now at `:727-728`). No other formatting changes were made. `pyflakes` does not
check E301 and `pycodestyle` is not installed in this environment; the fix was verified by
direct inspection of the surrounding lines.

### R-07 — `oversized` / `permanent` definite non-deliveries — **FIXED**

**Semantics established by tracing `_edit`:** both outcomes come from an explicit Telegram
**response** — `BadRequest` "too long" (`oversized`) and `BadRequest`/`Forbidden` matching
`_PERMANENT_EDIT_MARKERS` (`permanent`). Telegram answered and rejected the edit, so the
message was **not** changed: non-delivery is provable, unlike a timeout/connection failure.

**Decision:** retract the exact issued, unconsumed refs on both outcomes before
deactivating the target, using the existing scoped mechanism. `transient` continues to
retain (ambiguous). `retry` (`RetryAfter`) is left unchanged by this finding — see §4.

**Tests** (5): `test_r07_definite_rejection_retracts_undelivered_refs` (3 params:
too-long, can't-be-edited, chat-not-found) asserts the ref count returns to baseline and
the target is deactivated; `test_r07_transient_failure_keeps_refs_ambiguous` pins
retention; `test_r07_retry_after_keeps_refs_deferred` pins the deferred-retry behaviour.

**Mutation evidence.** Removing the two new retraction calls makes the **3**
definite-rejection tests fail while the 2 retention tests still pass. Restored
byte-for-byte.

---

## 3. Test results

### 3.1 Focused suites (final tree)

| Suite | Result |
|---|---|
| `test_reply_txt_file_button.py` + `test_callback_refs.py` + `test_cb_refs_helper.py` | **93 passed** (45.73 s) |
| `test_callback_ref_retraction_handlers.py` (new, R-02) | **19 passed** (11.46 s) |
| `test_automatic_conversation_refresh.py` + `…_remediation.py` | **92 passed** (60.69 s) |
| `test_handlers.py` + `test_keyboards.py` + `test_automatic_refresh_r01_r04_remediation.py` | **179 passed** (82.65 s) |

N-01 family invariants, N-04 fingerprint/no-op tests and the TXT callback-ref tests all
remain green inside the suites above; no assertion was weakened or removed.

### 3.2 Repeated determinism

The new tests (`-k "r01 or r02 or r05 or r07"`, 31 cases) were executed **10 consecutive
times** in separate processes: **10/10 passed, 0 failures** (2 m 33 s).

### 3.3 Broad safe Python suite

Same 20 Mini App/frontend exclusions as the preceding review, unchanged:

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

| Metric | Value |
|---|---|
| Collected | **4425** |
| Passed | **4423** |
| Failed | **1** (`test_autopush_security.py::test_credential_not_written_to_git_config`) |
| Skipped | **1** |
| Runtime | **1361.10 s (22:41)** |

Versus the preceding review (4394 collected / 4392 passed): **+31 tests, all new**, which
matches the added 6 (R-01) + 19 (R-02) + 1 (R-05) + 5 (R-07). No pre-existing test
regressed.

### 3.4 Environmental failure — reported separately, not hidden

| Run | Result |
|---|---|
| Original (in the broad suite above) | **1 failed** — `+ /usr/local/system/bin/git-credential-helper` |
| Same test, `GIT_CONFIG_GLOBAL=/dev/null` | **1 passed** |

The original broad-suite result is **not** a clean pass and is not represented as one. The
failure is environmental (this sandbox sets a global `credential.helper`) and unrelated to
this task.

### 3.5 Explicit non-claim

**No full-suite pass is claimed.** 20 Mini App/frontend files remain excluded, listed in
full above. Frontend (`node --test tests/frontend/*.test.js`) was not run: no frontend code
is in the delta.

---

## 4. Remaining limitations

1. **Ambiguous deliveries still retain refs.** By contract, a ref issued for a delivery
   that failed ambiguously (timeout/connection, or a failed Telegram call on the handler
   paths) stays until `TTL_SECONDS` (30 min). This is deliberate and documented, not a
   defect; it is the fail-closed direction.
2. **`retry` (`RetryAfter`) is unchanged by R-07.** Telegram answered 429, so the edit was
   not applied and retraction would be safe; this was left out of scope because R-07 named
   only `oversized`/`permanent`. The residual is bounded (one backoff interval, ≤15 min,
   then re-issued) and is pinned by `test_r07_retry_after_keeps_refs_deferred`. **Owner
   decision:** extend retraction to `retry` or keep as-is.
3. **`handlers._ref_issuer` is now unused** by production code (all five sites use
   `_IssuedRefs.issue`). It was left in place rather than deleted, to avoid unrelated
   churn in a remediation task. **Owner decision:** remove or keep.
4. **`pycodestyle` is not installed**, so E301 was verified by inspection rather than by a
   linter. `pyflakes` does not cover E301.
5. **The N-05 report was modified** (R-02 required it), so its previously published hash
   `700bc127…` no longer applies; the new hash is `b345b7cb…` and both are recorded in §1.1.
6. **No independent review of this delta.** This work was authored by the same agent that
   produced the review findings; see §7.

---

## 5. Quality gates and static analysis

| Check | Result |
|---|---|
| `pyflakes` on all six changed Python files + the new test module | **clean, exit 0** |
| `git diff --check` | **clean, exit 0** |
| `tools/check_quality_gates.py` | **G1–G7 all PASS**, `quality gates: OK`, exit 0 |

G1 six stages · G2 four templates · G3 AGENTS.md links + independence rule · G4 declared
tooling · G5 documentation links (15 resolved) · G6 status vocabulary (7 tokens) ·
G7 pytest.ini timeout/warning policy.

---

## 6. Mutation summary (all restored byte-for-byte)

| Finding | Mutation | Observed | Restored |
|---|---|---|---|
| R-01 | refresh reverted to `format_conversation_view` | 4 of 6 R-01 tests fail | ✅ hash-verified |
| R-02 | `_IssuedRefs.retract()` → `return 0` | 8 tests fail, all 5 sites | ✅ hash-verified |
| R-05 | both no-op guards disabled | fails at "capacity return caused an edit" | ✅ hash-verified |
| R-07 | the two new retraction calls removed | 3 definite-rejection tests fail; 2 retention tests still pass | ✅ hash-verified |

Every mutation was applied to a file copied beforehand, then restored by copy and confirmed
with `sha256sum` plus a zero-count check for mutation markers. No `git reset`, `git clean`,
or force operation was used.

---

## 7. Independence and acceptance

This task **remediated** findings from a review authored in the same agent lineage, and was
itself executed by that lineage. It is therefore **not** independent verification of its own
work, and no E6 status is claimed.

**Local completion ≠ owner acceptance.** `DONE_LOCAL` means the listed criteria were met and
evidenced on this machine. It does not mean the owner accepted the design decisions in §4,
nor that CI, independent review, or publication occurred.

---

## 8. Notion tracker — NOT UPDATED (no connection)

**Status: NOT UPDATED — no access available.** There is no Notion connector in this
environment: a tool search returns no Notion integration, `env | grep -i notion` is empty,
and the repository contains no Notion client. Per the task instructions this limitation is
disclosed rather than claimed as an update.

The tracker entry content is fully contained in §1–§7 so it can be transcribed verbatim:
Task ID, per-finding status, report path and SHA-256, actual test results, remaining
limitations, exact Git state, "local only", and **WP-2 = OPEN**.

---

## 9. Git and publication status

| Item | Status |
|---|---|
| Staged | **0** |
| Committed | **no** |
| Pushed | **no** |
| Branches / PRs / merges | **none** |
| CI | **not run** |
| Deployed / published | **no** |
| Notion modified | **no** |
| HEAD | `4ddcc5c7…` (unchanged) |

`git add .`, `git add -A`, broad staging, `git reset`, `git clean`, and force operations
were not used. All work is in the working tree.

---

## 10. Verdict

**`DONE_LOCAL`.** All seven findings were remediated and each is backed by tests that were
shown to fail when the fix is removed:

| Finding | Status | Evidence |
|---|---|---|
| R-01 | **FIXED** | shared `conversation_view_text`; 6 tests; 4 fail under mutation |
| R-02 | **FIXED** | `_IssuedRefs` on 5 sites; 19 tests; 8 fail under mutation; report §4.7.1 |
| R-03 | **FIXED** | `IssuedRef` alias used consistently; pyflakes clean |
| R-04 | **FIXED** | `1-(63/64)**12`; zero `61/64` occurrences remain |
| R-05 | **FIXED** | dedicated test; fails when both no-op guards are disabled |
| R-06 | **FIXED** | blank line restored at `refresh.py:727-728` |
| R-07 | **FIXED** | retract on `oversized`/`permanent`; 5 tests; 3 fail under mutation |

**WP-2 remains OPEN. E5, formal E6, E7 and E8 are not completed by this task.**
