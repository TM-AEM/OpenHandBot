# OHB2-PHASE2-WP2-POST-REVIEW-N01-N05-N04-REMEDIATION

**Task ID:** `OHB2-PHASE2-WP2-POST-REVIEW-N01-N05-N04-REMEDIATION`
**Date:** 2026-12-07
**Verdict:** **`DONE_LOCAL`**
**WP-2 status:** **OPEN** — no completion, no owner acceptance, no publication

---

## 1. Baseline identity and initial inventory

| Field | Value |
|---|---|
| Repository root | `/workspace/OpenHandBot` |
| Remote | `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Branch | `main` |
| Upstream | `origin/main` |
| HEAD (start = end) | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| Modified / untracked / staged / deleted | **6 / 6 / 0 / 0** |

Identities verified before any edit:

| Artifact | Expected | Actual | Match |
|---|---|---|---|
| Review report (outside repo) | `1ab26b6f…ba90e` | `1ab26b6f6ec76ff8481e84ef5d08b298c3d28c46c6d79d170d29851ab20ba90e` | exact |
| Remediation report | `ac8909ec…c512e` | `ac8909ec9208ccb0e93bb986d522f8ae841e6789f0e7df8d739858844e9c512e` | exact |
| N-05 report (start) | `b345b7cb…46ca` | `b345b7cb59c3096802a26ad20dcdef89bd26e76e5d41c4ae61427fe0ea9e46ca` | exact |
| `bot/db.py` | `b04cab17…5a9` | `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` | exact |
| `bot/handlers.py` | `4fe59354…00e` | `4fe59354b1531c3434753dce8859c6baba09afe75dfb9c4ad289e17f5f2ab00e` | exact |
| `bot/keyboards.py` | `14c52798…f25` | `14c5279800f904be80d91c45e01a6376322ddfad91df673bff8eb55687298f25` | exact |
| `bot/refresh.py` | `61bbc301…1b7` | `61bbc301f82229d8ba91e1df5130dc80bdaf7a1a0a10d6dfead6fd362693a1b7` | exact |
| `tests/test_automatic_conversation_refresh.py` | `291eb4ae…dbb` | `291eb4aed16b4636a5e8ea01aa01c38dd32ece51f16f7941f44b639dde314dbb` | exact |
| `tests/test_reply_txt_file_button.py` | `4d1c4734…cc5` | `4d1c4734c1ce8138fb5235f01d4d62add8411aede165a8dea8ea02260fe0fcc5` | exact |
| `tests/test_callback_ref_retraction_handlers.py` | `0cb8c06f…083` | `0cb8c06f77c6e4952d45ac7b20c1baea9e480ec3bf84fb5006f958c53a093083` | exact |

**No discrepancy.** The baseline matched the brief exactly, so the task proceeded rather
than reporting `BLOCKED`.

---

## 2. Findings addressed

| ID | Finding | Action | Result |
|---|---|---|---|
| **N-04** | 429/`retry` retained provably-undelivered refs until TTL | Implemented scoped retraction before `_defer` | **FIXED** |
| **N-05** | Remediation report and N-05 §4.7.1 contradicted each other on 429; §4.4 was stale since R-07 | Rewrote the outcome tables and the surrounding prose | **FIXED** |
| **N-01** | Two new PEP 8 E303 violations introduced by the previous remediation | Removed one blank line at each site | **FIXED** |
| **R-05 gap** | Explicit-reopen sub-case had no regression test | Added one test driving the real handler | **FIXED** |
| **`_ref_issuer`** | Dead, unscoped issuance helper | Evidence recorded; **not removed** (per instruction) | **DOCUMENTED** |

N-02 (report count slip), N-03 (self-referential `61/64` claim), N-06/N-07/N-08/N-09
were explicitly **out of scope** for this task and were not touched.

---

## 3. 429 semantics and implementation decision

### 3.1 What a 429 actually is

`RetryAfter` is raised by python-telegram-bot **only** from a server response carrying
`parameters.retry_after`. Verified in the installed library,
`.venv/lib/python3.11/site-packages/telegram/request/_baserequest.py:345-351`:

```python
parameters = response_data.get("parameters")
if parameters:
    ...
    retry_after = parameters.get("retry_after")
    if retry_after:
        raise RetryAfter(retry_after)
```

`RetryAfter.__doc__` — *"Raised when flood limits where exceeded"* — and its MRO is
`RetryAfter → TelegramError → Exception`. It is constructed from an **error response
body**, not from a socket timeout, a reset connection, or a local cancellation.

**Therefore:** Telegram *answered* and *refused* the request; the edit was not applied.
That is the same "provable non-delivery" class the code already accepts for `oversized`
and `permanent` — not the ambiguous class of a timeout.

### 3.2 The four conditions, each established

| Condition | Established by |
|---|---|
| 429 ⇒ rejected, not applied | PTB raises it only from an error response with `retry_after` (§3.1) |
| No ambiguous post-delivery state | The failure is an API *response*, not a timeout/connection/cancellation; `_edit` maps it to a distinct `retry` outcome |
| Retry issues **fresh** refs | `issued: list[IssuedRef] = []` is created per attempt (`refresh.py:532`); the next attempt re-renders via `self._ref_issuer(target, issued)` (`refresh.py:539`), so it can never reuse the retracted tokens |
| Retraction is scoped | `discard_callback_ref` deletes on `token + telegram_id + conversation_id + action_scope + consumed_at IS NULL`, returning `True` only on `rowcount == 1` (`db.py:10668`) |

### 3.3 Implementation

`bot/refresh.py:553-567`. Retraction runs **before** `_defer`, preserving the existing
backoff/`retry_after` scheduling:

```python
if outcome == "retry":
    # N-04: 429 is an explicit rejection ...
    self._retract_undelivered_refs(target, issued)
    self._defer(target, "Telegram RetryAfter", retry_after=retry_after)
    return
```

Unchanged on purpose:

- `transient` (timeout / connection / `asyncio.TimeoutError`) still **retains** refs.
- `oversized` / `permanent` still retract and deactivate (R-07).
- No exactly-once claim is made anywhere; the class docstrings and report state the
  opposite explicitly.

Two comments that the change made false were corrected: the block above `issued`
(`refresh.py:526-531`) and rule 3 of `_retract_undelivered_refs`' docstring
(`refresh.py:379-383`).

---

## 4. Tests proving safe retraction and ambiguous retention

Added to `tests/test_automatic_conversation_refresh.py`:

| Test | Proves |
|---|---|
| `test_n04_retry_429_retracts_only_rejected_attempt_refs` (2003) | 429 retracts exactly the attempt's refs; a **foreign-conversation** ref and a **consumed** ref survive; the target is still `active` with `failures ≥ 1` and a new `next_check_at` (scheduling intact, not deactivated) |
| `test_n04_retry_429_next_attempt_issues_fresh_valid_refs` (2035) | After a 429, the next attempt delivers; every ref button has exactly one live row bound to owner + conversation + scope, unconsumed; `count == len(payloads)` (no stale rows) and no duplicate tokens |
| `test_n04_repeated_retry_429_does_not_leak_refs` (2065) | Four consecutive 429 attempts leave `[0, 0, 0, 0]` rows — the leak is gone |
| `test_n04_transient_failure_still_retains_refs` (2082) | Ambiguous failure still **increases** the row count — N-04 did not touch `transient` |

`test_r07_retry_after_defers_target` was **renamed** from
`test_r07_retry_after_keeps_refs_deferred`, because the old name asserted the opposite
of the new behaviour. It still pins only deferral; the ref lifecycle moved to the N-04
tests. The old name appears in two earlier hash-pinned reports; this note is the
forward pointer, and those reports were **not** rewritten.

**Mutation.** Removing the retraction call from the `retry` branch ⇒
**3 failed, 6 passed**: the three 429 tests fail (`assert 4 == 0` on the leak test),
while `test_n04_transient_failure_still_retains_refs` and both R-07 retention tests
correctly still pass. `bot/refresh.py` restored byte-for-byte
(`74bc2d8f…97f0`, `cmp` clean, zero markers).

---

## 5. N-05 documentation correction

The contradiction had **two** sources, not one.

### 5.1 §4.4 "Confirmed non-delivery vs ambiguous outcome" — was stale since R-07

The table lumped `RetryAfter / permanent / oversized / transient` into one
"**ambiguous** → kept" row. That was already wrong after R-07 (which retracts
`oversized`/`permanent`) and the previous task fixed only §4.7.1, leaving the duplicate.
Rewritten into distinct rows:

- `oversized` / `permanent` → **retracted** (explicit rejection, R-07)
- `retry` / `RetryAfter` (429) → **retracted** (explicit rejection, N-04)
- `transient` → ambiguous, kept
- cancellation while awaiting → ambiguous, kept

The accompanying paragraph ("`_edit` is *not* wrapped in a retraction") was false and
was replaced with the actual rule: retract only when the outcome proves the edit was
not applied.

### 5.2 §4.7.1 — scope table

`retry` moved out of the "ambiguous → retain" column into the "provable → retract"
column; the ambiguous column is now exactly `transient`. Added an explicit statement
that **the dividing line is whether Telegram answered**, and that PTB raises
`RetryAfter` only from a 429 response.

### 5.3 Other wording

- §4.2 ("before that point non-delivery is provable; after it, the outcome is
  ambiguous") now names the explicit-error-response exception.
- §8 item 1 now states that 429 is **not** part of the ambiguous residual.
- §7.2 **added** (not substituted): a "current state" hash table, because §1.1 and §7.1
  are the historical start/final records of that task. Rewriting them would falsify
  that record; instead the current hashes are given explicitly and the reader is told
  which table to use.

Preserved: the **no-exactly-once** guarantee, the statement that handler-path delivery
failures remain ambiguous and retained, and the note that the guarantee is not
system-wide.

New N-05 report hash: `51ae6eb6298c882d84fdc66162b7951bcd4af264c38ec146b1771811d1564e12`
(was `b345b7cb…46ca`). Recorded in §12 below and in the delivery message.

---

## 6. E303 corrections

Verified locations before the fix (both introduced by the previous remediation):

| File | Pre-fix | Structure | Fix |
|---|---|---|---|
| `bot/keyboards.py` | 144–146 | 3 blank lines before `def _btn` | one removed |
| `bot/handlers.py` | 389–391 | 3 blank lines before `def _callback_token` | one removed |

Post-fix: `def _btn` at `keyboards.py:146`, `def _callback_token` at
`handlers.py:392`, each preceded by exactly **two** blank lines (PEP 8 for top-level
definitions). A scan of `bot/db.py`, `bot/handlers.py`, `bot/keyboards.py`,
`bot/refresh.py` for runs of ≥ 3 blank lines now returns **none**.

E301 before `_defer` (`refresh.py:753` blank, `:754` def) is intact.

**`pycodestyle` is not installed** (`No module named pycodestyle`). These fixes were
verified by inspection (`cat -A` and a blank-run scan), not by a linter. `pyflakes`
does not implement E303, so its clean result says nothing about this.

---

## 7. R-05 explicit-reopen regression coverage

`test_r05_explicit_reopen_restores_full_button_set`
(`tests/test_automatic_conversation_refresh.py:2101`), with `MAX_ROWS = 8`, one shared
database and one shared `ConversationRefreshService`:

1. Initial refresh delivers the full set — asserts `{status, cost, copy, txt} ⊆ full`.
2. Capacity is filled to 6/8, content changes → delivered set is exactly
   `["copy", "txt"]`, and `set(degraded) < full_set`.
3. All rows are deleted; the **real** `h._open_conversation_view` runs against the same
   DB → reopened set **equals** `full_set`.
4. Every ref button has exactly one live row: unique tokens, `count == len(payloads)`,
   `consumed_at is None`, scope matches, `conversation_id == CID`,
   `telegram_id == OWNER_ID` — no stale or duplicate rows.
5. A following unchanged refresh performs **no** edit and issues **no** new refs, so the
   capacity-return no-op policy is unchanged.

This complements, and does not replace,
`test_r05_capacity_return_alone_does_not_restore_buttons`.

**Mutation.** Making the open path pass `refs=kb.preview_ref` (so no real refs are
issued) ⇒ the new test **fails** at the ref-count assertion, while the original
capacity-return test still passes. Proves the new test asserts real, bound refs and not
merely button presence. `bot/handlers.py` restored byte-for-byte
(`65169ea2…a170`, `cmp` clean, zero markers).

---

## 8. `_ref_issuer` reachability and recommendation

**It is dead code.** Repo-wide search (`grep -rn "_ref_issuer"` over all file types,
excluding `.venv`, `node_modules`, `.git`, `*.pyc`):

| Location | Kind | Used? |
|---|---|---|
| `bot/handlers.py:317` | **definition** | **never called** |
| `bot/refresh.py:342` | different method on `ConversationRefreshService` | used at `refresh.py:539` |
| `tests/test_automatic_conversation_refresh.py:1347,1388,1482,1585` | `service._ref_issuer = wrapped` | monkeypatch of the **refresh** method |
| `docs/**`, `.agent/PROGRESS.md` | prose | historical |

No call site, no import, no `getattr(...)`, no string reference to
`handlers._ref_issuer`. `pyflakes` does not flag unused module-level functions, so its
clean result is not evidence either way.

**Additional finding:** `from typing import Callable` (`handlers.py:15`) is used **only**
by that helper's return annotation (`:319`). Deleting the function without also
deleting the import would make `pyflakes` fail.

**Recommendation:** delete both the helper and the `Callable` import in a **separate,
narrowly authorised cleanup task**. It is not required for correctness — all five sites
already use `_IssuedRefs.issue` — but it is the old unscoped issuance pattern sitting
next to its replacement, so it is a latent hazard. **Not removed in this task**, as
instructed.

---

## 9. Preserved behaviour

No regression in any of the following (all suites green, §10):

- **R-01** shared `conversation_view_text` builder + long-ID note preservation.
- **R-02** scoped retraction across all five handler issuance sites.
- **R-03** `IssuedRef` typing.
- **R-04** corrected probability formula.
- **R-05** capacity-return no-op behaviour.
- **R-06** restored E301.
- **R-07** `oversized` / `permanent` retraction.
- **N-01** family-observation protections.
- **N-05** scoped SQL deletion + ambiguous-delivery retention.
- TXT missing-conversation protection.

Not changed: token format, TTL (`1800 s`), capacity (`5000`), binding semantics,
single-use behaviour, fail-closed behaviour, Arabic UI. `bot/db.py` was **not** touched
(hash identical to baseline, §12).

---

## 10. Test results

### Focused

| Suite | Command | Result |
|---|---|---|
| Refresh + remediation (R-01/R-05/R-07/N-04) | `pytest -q tests/test_automatic_conversation_refresh.py tests/test_automatic_conversation_refresh_remediation.py` | **97 passed** (42.05 s) |
| R-02 handler retraction | `pytest -q tests/test_callback_ref_retraction_handlers.py` | **19 passed** (7.48 s) |
| TXT + callback refs + helper | `pytest -q tests/test_reply_txt_file_button.py tests/test_callback_refs.py tests/test_cb_refs_helper.py` | **93 passed** (28.96 s) |
| Handlers + keyboards | `pytest -q tests/test_handlers.py tests/test_keyboards.py` | **157 passed** (45.15 s) |

### Broad (same 20 Mini App/frontend exclusions, unchanged)

```
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  --ignore=tests/_miniapp_helpers.py --ignore=tests/test_frontend_ops.py \
  --ignore=tests/test_real_http_miniapp_download.py --ignore=tests/test_miniapp_api.py \
  --ignore=tests/test_miniapp_attachment_download_mt2.py --ignore=tests/test_miniapp_config.py \
  --ignore=tests/test_miniapp_cost.py --ignore=tests/test_miniapp_creation_jobs.py \
  --ignore=tests/test_miniapp_features.py --ignore=tests/test_miniapp_files.py \
  --ignore=tests/test_miniapp_full_reply.py --ignore=tests/test_miniapp_http_journeys.py \
  --ignore=tests/test_miniapp_inbox.py --ignore=tests/test_miniapp_inbox_manage.py \
  --ignore=tests/test_miniapp_initdata.py --ignore=tests/test_miniapp_integration.py \
  --ignore=tests/test_miniapp_operations.py --ignore=tests/test_miniapp_ratelimit.py \
  --ignore=tests/test_miniapp_reconcile.py --ignore=tests/test_miniapp_session_persistence.py
```

| Metric | Value |
|---|---|
| Collected | **4430** (4428 + 1 + 1) |
| Passed | **4428** |
| Failed | **1** |
| Skipped | **1** |
| Runtime | **1252.00 s (20:51)** |

Previous broad run was 4425 collected / 4423 passed; this run adds exactly the 5 new
tests (4 N-04 + 1 R-05), so the delta is fully accounted for.

**The one failure is environmental, and this is NOT a clean full-suite pass:**

```
FAILED tests/test_autopush_security.py::test_credential_not_written_to_git_config
AssertionError: assert '/usr/local/system/bin/git-credential-helper' == ''
```

| Run | Result |
|---|---|
| As-is | **1 failed** |
| `GIT_CONFIG_GLOBAL=/dev/null` | **1 passed** |

`git config --global --get credential.helper` → `/usr/local/system/bin/git-credential-helper`
(sandbox-level, unrelated to this code). Reported separately; the original failure is
not concealed.

### Determinism

`NEW_TESTS_DETERMINISM pass=20 fail=0 elapsed=71s` — 20 independent processes of
`-k "n04 or r05"`.

### Mutation summary

| Mutation | File | Tests | Result |
|---|---|---|---|
| Remove retraction on `retry` | `bot/refresh.py` | `-k "n04 or r07"` | **3 failed, 6 passed** |
| Open path issues no real refs | `bot/handlers.py` | `-k r05` | **1 failed, 1 passed** |

Both restored byte-for-byte (`cmp` clean, hashes as in §12, zero markers).

---

## 11. Static checks

| Check | Result |
|---|---|
| `pyflakes` (7 reviewed files) | clean, rc=0 |
| `git diff --check` | clean, rc=0 |
| `tools/check_quality_gates.py` | **G1–G7 PASS**, rc=0 |
| `pycodestyle` | **not installed** — E303/E301 verified by inspection only |

---

## 12. Changed-file inventory

| File | Change | Final SHA-256 |
|---|---|---|
| `bot/refresh.py` | N-04 retraction on `retry`; 2 stale comments corrected | `74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0` |
| `bot/handlers.py` | N-01: one blank line removed (E303) | `65169ea2096887d23366df4ea0649a116edd8243622de587901f1d14976aa170` |
| `bot/keyboards.py` | N-01: one blank line removed (E303) | `e0498335eb937595f333150860f42361e773f163d03ce96bbeaf79828409c3c4` |
| `tests/test_automatic_conversation_refresh.py` | 4 N-04 tests, 1 R-05 reopen test, 1 test renamed | `30688447e2d6a45bbff0f1d6ed072095f2a5be54d473b59f4f18290ec74232d1` |
| `docs/reviews/…F01-N01-N04-N05-REMEDIATION-20261207.md` | N-05: §4.4, §4.7.1, §4.2, §8.1 corrected; §7.2 added | `51ae6eb6298c882d84fdc66162b7951bcd4af264c38ec146b1771811d1564e12` |
| `docs/reviews/…POST-REVIEW-REMEDIATION-20261207.md` | this report (**new**) | recorded in the delivery message |

Untouched and verified unchanged: `bot/db.py` (`b04cab17…5a9`),
`tests/test_reply_txt_file_button.py` (`4d1c4734…cc5`),
`tests/test_callback_ref_retraction_handlers.py` (`0cb8c06f…083`), the remediation
report (`ac8909ec…c512e`), and the four preserved review reports.

`git diff --numstat` (vs `4ddcc5c7`): `handlers.py` +163/−33, `keyboards.py` +45/−1,
`refresh.py` +165/−39, `test_automatic_conversation_refresh.py` +1384/−3.

---

## 13. Final Git state

| Check | Baseline | Final | Match |
|---|---|---|---|
| HEAD | `4ddcc5c7…` | `4ddcc5c7…` | ✅ |
| Branch | `main` | `main` | ✅ |
| Staged | 0 | 0 | ✅ |
| Deleted | 0 | 0 | ✅ |
| Modified | 6 | 6 | ✅ |
| Untracked | 6 | **7** (this report added) | expected |

No commit, push, branch, PR, merge, deploy, publish, CI run, `git reset`, `git clean`,
force operation, broad deletion, or broad staging. No `git add`. No Telegram contact, no
production credentials, no Mini App/frontend file touched, no database mutation outside
the tests' own temporary SQLite files.

---

## 14. Remaining risks and owner decisions

1. **`_ref_issuer` removal** — authorised separately; must also drop
   `from typing import Callable` (§8).
2. **Ambiguous deliveries still retain refs** — by contract. A timeout or cancellation
   after the request was sent may leave a ref live until TTL (30 min). Deliberate,
   documented, and unchanged by N-04.
3. **Test rename** — `test_r07_retry_after_keeps_refs_deferred` →
   `test_r07_retry_after_defers_target`. Two earlier hash-pinned reports still use the
   old name; they were preserved as historical records rather than rewritten.
4. **N-02/N-03/N-06/N-07/N-08/N-09 remain open** — outside this task's scope.
5. **Formal E6 independence** — not established. This remediation was produced by the
   same lineage that wrote the review and the earlier remediation.
6. **Notion tracker** — not updated; see §15.

---

## 15. Notion tracker — NOT UPDATED

**Status: NOT UPDATED — no access available.** `~/.codebuddy/.mcp.json` declares only
`scheduler-assistant` and `space-library`; there is no Notion server, no Notion
credential in the environment, and no Notion client in the repository. I did **not**
touch the «قائمة» page and **do not claim** I did. Everything needed for a verbatim
transcription is in §1–§14.

---

## 16. Status separation

| Layer | Status | Basis |
|---|---|---|
| Local implementation | **`DONE_LOCAL`** | N-04, N-05, N-01, R-05 gap all addressed and evidenced |
| Test verification | **PASS (local)** | 97/19/93/157 focused; broad 4428 passed with 1 environmental failure, reported as-is |
| Independent review (E6) | **NOT ESTABLISHED** | Same lineage authored review and remediation |
| Owner acceptance (E7) | **NOT GRANTED** | Decisions in §14 remain open |
| Git publication (E8) | **NOT DONE** | Nothing committed, pushed, or published |
| CI (E5) | **NOT RUN** | Local execution only |

**WP-2 MUST REMAIN OPEN.**
