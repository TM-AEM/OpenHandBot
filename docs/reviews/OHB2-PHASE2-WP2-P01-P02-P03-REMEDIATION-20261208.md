# OHB2-PHASE2-WP2 — P-01 / P-02 / P-03 Remediation

**Task ID:** `OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION`
**Date:** 2026-12-08
**Verdict:** **`DONE_LOCAL`**
**WP-2 status:** **OPEN** — no completion, no owner acceptance, no publication

This report is local implementation evidence only. It is **not** independent review (E6),
**not** owner acceptance (E7), and **not** CI (E5) or publication (E8). Nothing was
committed, staged, pushed, or deployed.

---

## 1. Baseline audit

### 1.1 Repository identity

| Field | Expected | Actual | Match |
|---|---|---|---|
| Repository path | `/workspace/OpenHandBot` | `/workspace/OpenHandBot` | ✅ |
| Branch | `main` | `main` | ✅ |
| HEAD | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` | ✅ |
| Upstream | `origin/main` | `origin/main` | ✅ |
| Modified | 6 | **6** | ✅ |
| Untracked | 7 | **7** | ✅ |
| Staged | 0 | **0** | ✅ |
| Deleted | 0 | **0** | ✅ |
| Ignored entries | (not pinned) | **12** | recorded |

### 1.2 Baseline hashes

| Artifact | Expected | Actual | Match |
|---|---|---|---|
| Independent-review report | `e9b361114d8050f26a9e6f822fc40a6507422c89066237cb399084b652588a92` | identical | **exact** |
| Post-review remediation report | `75ae791ecb59a583ad2a649560d03445218c9ac919a056f94d7b1f4cfca417f7` | identical | **exact** |
| `bot/handlers.py` | `65169ea2…a170` | `65169ea2096887d23366df4ea0649a116edd8243622de587901f1d14976aa170` | exact |
| `bot/refresh.py` | `74bc2d8f…97f0` | `74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0` | exact |
| `bot/keyboards.py` | `e0498335…3c4` | `e0498335eb937595f333150860f42361e773f163d03ce96bbeaf79828409c3c4` | exact |
| `bot/db.py` | `b04cab17…5a9` | `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` | exact |
| `tests/test_automatic_conversation_refresh.py` | `30688447…2d1` | `30688447e2d6a45bbff0f1d6ed072095f2a5be54d473b59f4f18290ec74232d1` | exact |
| `tests/test_reply_txt_file_button.py` | `4d1c4734…cc5` | `4d1c4734c1ce8138fb5235f01d4d62add8411aede165a8dea8ea02260fe0fcc5` | exact |
| `tests/test_callback_ref_retraction_handlers.py` | `0cb8c06f…083` | `0cb8c06f77c6e4952d45ac7b20c1baea9e480ec3bf84fb5006f958c53a093083` | exact |
| N-05 report | `51ae6eb6…4e12` | `51ae6eb6298c882d84fdc66162b7951bcd4af264c38ec146b1771811d1564e12` | exact |

**No discrepancy — the task proceeded; `BLOCKED` was not warranted.**

### 1.3 Resume after the rate-limit interruption

The execution was interrupted by an HTTP 429 after the baseline audit and the read-only
inspection of P-01/P-02. On resume the working tree was re-inspected **before** any edit:

> All seven file hashes and both report hashes were **byte-identical** to the values
> recorded in §1.2, and the inventory was still 6 / 7 / 0 / 0.

**Conclusion: the interrupted run made no partial changes.** It had only read files; no
write had occurred. Nothing was reset, cleaned, stashed, or discarded on resume.

---

## 2. P-01 — `_IssuedRefs` contract corrected

### 2.1 What was wrong

`bot/handlers.py:329-343` asserted two things that N-04 had already made false:

1. *"the same contract as `bot.refresh._retract_undelivered_refs`"* — since N-04 that
   function also retracts **after** the `await` when Telegram returns an explicit
   rejection.
2. *"retraction is permitted only before the `await`; after the `await` the outcome is
   ambiguous so retraction is forbidden"* — stated as a general rule, while the refresh
   path retracts post-`await` on `oversized`, `permanent`, and `RetryAfter`/429.

The **behaviour** in `handlers.py` was, and remains, correct. Only the stated contract
was stale.

### 2.2 What the code actually does (verified before writing)

| Fact | Evidence |
|---|---|
| `retract()` has exactly **one** call site | `grep -rn "\.retract()" bot/` → `bot/handlers.py:388` only |
| That site is the `_issued_refs` context manager's `except BaseException` | `handlers.py:384-389` |
| The manager wraps **only** keyboard construction; the block closes before delivery | `handlers.py:1647-1656` (and the other four sites at `:458, :2092, :2290, :2342`) |
| No handler path retracts after a delivery `await` | only one `.retract()` call site exists, inside the pre-await block |
| `RetryAfter` is never wired to ref retraction in handlers | the file's `RetryAfter` usage (`:25, :923`) belongs to `_is_transient_operational_error`, which governs **outbox batch retry** (OHB2-WP-04), not the ref lifecycle |

### 2.3 What was changed

Documentation only. The docstring now states, accurately:

- the class collects `(scope, token)` and `retract()` deletes **only those rows**, under
  the unchanged `token + owner + conversation + scope + consumed_at IS NULL` predicate;
- the thing that separates "this delivery's ref" from "an earlier delivery's ref" is the
  `issued` list itself — **there is no schema column** that distinguishes them (this is
  the design fact P-03's test pins);
- on handler paths `retract()` runs only from `_issued_refs`, i.e. always **before** any
  Telegram `await`; after the delivery `await` every failure — **including an explicit
  Telegram rejection** — is treated as ambiguous and the refs stay until TTL;
- this is deliberately **stricter** than `_retract_undelivered_refs`, which additionally
  retracts post-`await` on `oversized` / `permanent` / `RetryAfter` (429 with
  `parameters.retry_after`), because that path classifies `_edit`'s outcome and the
  handler paths have no such wiring;
- no exactly-once guarantee is implied in either case.

The ownership / conversation / scope / unconsumed constraints were **not weakened** —
they are restated verbatim in meaning and remain enforced by `discard_callback_ref`.

### 2.4 Evidence that runtime behaviour did not change

`bot/handlers.py` was diffed against the byte-exact `65169ea2…` snapshot at
`/root/.codebuddy/artifact/…/pr_backup/handlers.py`:

```
$ diff -u <snapshot> bot/handlers.py
@@ -329,15 +329,29 @@   ← exactly ONE hunk, entirely inside the class docstring
```

Every `-`/`+` line in that hunk is docstring text; no statement, expression, signature,
default, decorator, or import changed.

Proven structurally as well — the module AST is **identical** once docstrings are
stripped:

```
AST identical after stripping docstrings: True
```

`pyflakes` rc=0 and the full `test_handlers.py` + `test_keyboards.py` suite (157 passed)
confirm the file still parses and behaves as before.

---

## 3. P-02 — N-05 §8.6 corrected

### 3.1 What was wrong

§8.6 stated that the flaky TXT test "was left unmodified" and "will intermittently
redden CI (E5)". That was true only at the time that report was written. The test was
subsequently rewritten by `OHB2-PHASE2-WP2-FLAKY-TXT-REF-TEST-FIX`, so the CI-risk
sentence had become false against the current tree.

### 3.2 What the source actually shows

`tests/test_reply_txt_file_button.py:342-354` — same test name,
`test_txt_ref_for_missing_conversation_cannot_fall_back` — documents the rewrite in its
own docstring: the previous `assert "B" not in payload` was probabilistically invalid
(`1-(63/64)**12 ≈ 17.22%`, measured 17.27% over 200,000 tokens) and was replaced by
deterministic assertions. The body now checks:

- `txt:` prefix, single separator, 12-character token from the declared alphabet;
- the DB row bound to owner + conversation `B` + scope `txt`, still unconsumed;
- fail-closed rejection: no document delivered, no `exchange` read, one `conv` lookup;
- no fallback — `client.returned_ids == [["B"]]`;
- a user-visible rejection message, no edit claiming success.

Identifier privacy moved to `test_txt_payload_length_independent_of_conversation_id_length`.

The rewrite is corroborated by
`docs/reviews/OHB2-PHASE2-WP2-FLAKY-TXT-REF-TEST-FIX-20261207.md` (task ID
`OHB2-PHASE2-WP2-FLAKY-TXT-REF-TEST-FIX`, `DONE_LOCAL`).

### 3.3 What was changed

Two documentation edits in
`docs/reviews/OHB2-PHASE2-WP2-F01-N01-N04-N05-REMEDIATION-20261207.md`:

1. **§8.6** — the original finding text is **preserved verbatim**; a dated blockquote
   "Correction (2026-12-08, task `OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION`)" was added
   beneath it, recording that the paragraph describes the state **at the time of that
   task only**, naming the fixing task and its report, and stating the actual change with
   the exact test name and line range. The CI-risk sentence is explicitly marked as no
   longer applying to the current tree.

2. **§7.2 forward pointer** — a second dated blockquote was added because **this very
   task** invalidated §7.2's "current state" hash table for two files
   (`bot/handlers.py`, `tests/test_automatic_conversation_refresh.py`). Without it, P-02
   would have been re-created in the same file by the P-01/P-03 edits. The pointer records
   the new facts (P-01 = docstring only, no runtime change; P-03 = one added test, now 72
   unique `def test_`) and directs the reader to §7 of this report for authoritative
   hashes. **The §7.2 table itself was left unmodified**, following the convention §7.2
   already sets for §1.1 and §7.1.

No historical section was rewritten. No unrelated section was touched. The test was not
changed to match documentation — the documentation was changed to match the test.

Net effect: report grew 521 → **549** lines (+28).

---

## 4. P-03 — same-conversation protection regression test

### 4.1 Design constraint discovered first

The schema has **no delivery identifier**. `callback_refs` is keyed by `token` and scoped
by `(telegram_id, conversation_id, action_scope, consumed_at, created_at, expires_at)`.
Therefore "this delivery's ref" and "an earlier delivery's ref" are distinguishable
**only** by membership in the `issued` list passed to `_retract_undelivered_refs`.

This is not a limitation that blocks the test — it *is* the property worth pinning. The
test therefore asserts exactly that boundary, using the real production helper and real
SQL. No schema change, migration, or production change was made or needed.

### 4.2 The test

`tests/test_automatic_conversation_refresh.py`:
`test_n04_retry_429_preserves_earlier_delivery_refs_same_conversation` (+59 lines).

It drives the **real** `ConversationRefreshService.refresh` against a real
`Database(tmp_path/…sqlite3)` with the real keyboard builder; only the Telegram transport
(`FakeBot`) is stubbed.

Fixture states, in order:

| # | State | How it is created | Role |
|---|---|---|---|
| a | **Earlier delivery**, same owner + conversation + scopes, live and unconsumed | a genuine successful `service.refresh(...)` → 4 real refs taken from the delivered markup | must **survive** a later 429 |
| b | **Consumed** ref, same conversation | `db.issue_callback_ref(CID, OWNER_ID, "cost")` + `_consume(...)` | must survive |
| c | **Foreign conversation** ref | `db.issue_callback_ref("b"*32, OWNER_ID, "status")` | must survive |
| d | **Rejected attempt's** refs | a content change + `bot.edit_error = RetryAfter(3)` | must be retracted |

Baseline after seeding: `count_callback_refs() == 6`.

### 4.3 Assertions

1. `len(bot.edits) == 1` — the rejected attempt delivered nothing.
2. `db.count_callback_refs() == baseline` — retraction removed exactly the attempt's four
   rows, no more and no fewer.
3. `live == {earlier tokens} | {consumed, foreign}` — set equality, so an over-retraction
   *and* an under-retraction both fail.
4. For each earlier token: still live, `lookup_callback_ref` not `None`,
   `consumed_at is None`, `action_scope` matches, `conversation_id == CID`,
   `telegram_id == OWNER_ID` — the buttons the user is currently looking at remain valid
   and correctly bound.
5. `consumed` and `foreign` still live.
6. Retry succeeds afterwards: 4 **fresh** tokens, `not (fresh & earlier)` (no reuse of a
   retracted token), and `count == baseline + 4` — retry behaviour and fresh-ref issuance
   unchanged.

The test is deterministic (no timing, no randomness in assertions, isolated `tmp_path`)
and uses only existing helpers (`_seed_changed`, `_refresh`, `_reference_payloads`,
`_issued_tokens`, `_consume`).

### 4.4 Mutation result — the test is not vacuous

Two independent mutations were applied to `bot/refresh.py`, each restored from a
byte-exact backup.

**M1 — weaken to scope-wide delete** (`_retract_undelivered_refs` deletes every
unconsumed row for `owner + conversation + scope` instead of the exact token):

```
$ pytest -q tests/test_automatic_conversation_refresh.py -k "n04"
FAILED test_n04_retry_429_preserves_earlier_delivery_refs_same_conversation
E  AssertionError: retraction removed the wrong rows
E  assert 2 == 6
1 failed, 4 passed, 69 deselected in 3.23s     (rc=1)
```

**M2 — weaken to conversation-wide delete** (all unconsumed rows for the conversation):

```
FAILED test_n04_retry_429_preserves_earlier_delivery_refs_same_conversation
E  assert 2 == 6
1 failed, 4 passed, 69 deselected in 3.22s     (rc=1)
```

In **both** mutations the new test is the **only** failure — the four pre-existing N-04
tests still pass. That is direct evidence that the gap P-03 described was real and that
this test is now the sole guard for it.

Restoration after each mutation:

```
$ cp -p /tmp/p03/refresh.py.bak bot/refresh.py
$ cmp /tmp/p03/refresh.py.bak bot/refresh.py   → identical
$ sha256sum bot/refresh.py → 74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0
$ grep -c MUTATION bot/refresh.py → 0
```

Post-restore suite: **5 passed** (4 existing + 1 new), rc=0.

---

## 5. Test results

All commands run from `/workspace/OpenHandBot` with `PYTHONDONTWRITEBYTECODE=1` and
`-p no:cacheprovider`. Exit codes captured explicitly.

### 5.1 Focused

| # | Command | Result | Duration | rc |
|---|---|---|---|---|
| 1 | `pytest -q tests/test_automatic_conversation_refresh.py -k "preserves_earlier_delivery_refs"` | **1 passed**, 73 deselected | 1.08 s | **0** |
| 2 | `pytest -q tests/test_automatic_conversation_refresh.py -k "n04"` | **5 passed**, 69 deselected | 3.18 s | **0** |
| 3 | `pytest -q tests/test_automatic_conversation_refresh.py tests/test_automatic_conversation_refresh_remediation.py` | **98 passed** | 47.62 s | **0** |
| 4 | `pytest -q tests/test_callback_ref_retraction_handlers.py` | **19 passed** | 8.57 s | **0** |
| 5 | `pytest -q tests/test_reply_txt_file_button.py tests/test_callback_refs.py tests/test_cb_refs_helper.py` | **93 passed** | 33.20 s | **0** |
| 6 | `pytest -q tests/test_handlers.py tests/test_keyboards.py` | **157 passed** | 50.64 s | **0** |

Deltas vs the pre-task baseline: suite 3 went 97 → **98** (+1, the new P-03 test); suites
4, 5, 6 are unchanged at 19 / 93 / 157, confirming P-01 and P-02 changed no behaviour.

### 5.2 Broad Python suite — original result, reported as-is

Exactly the same 20 Mini App/frontend exclusions as the previous remediation:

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

| Metric | Previous baseline | This run | Delta |
|---|---|---|---|
| Collected | 4430 | **4431** | +1 |
| Passed | 4428 | **4429** | **+1** |
| Failed | 1 | **1** | 0 |
| Skipped | 1 | **1** | 0 |
| Runtime | 1111.00 s | **1417.45 s (23:37)** | environment load |
| Exit code | 1 | **1** | — |

```
1 failed, 4429 passed, 1 skipped in 1417.45s (0:23:37)
BROAD_RC=1
```

**This is NOT a clean full-suite pass.**

The single failure is the known environmental one:

```
FAILED tests/test_autopush_security.py::test_credential_not_written_to_git_config
  >  assert helper.stdout.strip() == ""
  E  AssertionError: assert '/usr/local/s...ential-helper' == ''
```

Cause: the sandbox configures a global helper —
`git config --global --get credential.helper` → `/usr/local/system/bin/git-credential-helper`.
The test asserts none is configured. **Not related to this task's changes.**

**Isolated workaround, reported separately and NOT merged into the number above:**

```
$ GIT_CONFIG_GLOBAL=/dev/null pytest -q tests/test_autopush_security.py::test_credential_not_written_to_git_config
1 passed in 0.08s     (rc=0)
```

The skip is also environmental and unrelated:
`tests/test_reaper_thread_affinity.py::test_permission_error_is_retryable_and_keeps_db_on_loop`,
skipped because `os.geteuid() == 0` in this sandbox.

The +1 collected / +1 passed delta is fully accounted for by the new P-03 test. **No
regression was introduced.** The 20 exclusions are inherited by instruction and are not
re-justified here; the broad figure therefore covers 4431 of the 4841 collectible tests.

---

## 6. Quality gates and static checks

| Check | Command | Result |
|---|---|---|
| `pyflakes` | `.venv/bin/python -m pyflakes bot/db.py bot/handlers.py bot/keyboards.py bot/refresh.py tests/test_automatic_conversation_refresh.py tests/test_reply_txt_file_button.py tests/test_callback_ref_retraction_handlers.py` | **clean, rc=0** |
| `git diff --check` | `git diff --check` | **clean, rc=0** |
| G1–G7 | `.venv/bin/python tools/check_quality_gates.py` | **G1–G7 PASS**, `quality gates: OK`, **rc=0** |
| `pycodestyle` | `.venv/bin/python -m pycodestyle --version` | **NOT INSTALLED** (`No module named pycodestyle`) |

**No PEP 8 linter claim is made.** `pycodestyle` is unavailable in this environment and
was not installed (out of scope for this task). `pyflakes` does not implement the E3xx
checks, so its clean result says nothing about them. The new test code follows the
surrounding file's formatting by inspection; that is not a linter result.

---

## 7. Changed files and hashes

| File | Change | Before | After |
|---|---|---|---|
| `bot/handlers.py` | **P-01** — `_IssuedRefs` docstring replaced. Documentation only; AST identical after stripping docstrings. | `65169ea2…a170` | `b9470bc507e6c9e86eec5656f0df2892ebbf50fee3b5f35f2e5c69d2d90dfc08` |
| `docs/reviews/…F01-N01-N04-N05-REMEDIATION-20261207.md` | **P-02** — §8.6 dated correction; §7.2 dated forward pointer. 521 → 549 lines. | `51ae6eb6…4e12` | `22724939d672f6246dbb043ca17d4a445892f4b0ab09eab12784c1ba3134cb61` |
| `tests/test_automatic_conversation_refresh.py` | **P-03** — one new regression test (+59 lines). 71 → 72 unique `def test_`. | `30688447…2d1` | `32e1a1dcc57b08b935d1494fcfbc5613ef7be14659fe50558decdef722468d7c` |
| `docs/reviews/OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION-20261208.md` | this report (**new**) | — | recorded in the delivery message |

**Verified untouched** (hashes unchanged from §1.2):

- `bot/db.py` — `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` (no schema or SQL change)
- `bot/refresh.py` — `74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0` (mutated twice, restored byte-for-byte)
- `bot/keyboards.py` — `e0498335eb937595f333150860f42361e773f163d03ce96bbeaf79828409c3c4`
- `tests/test_reply_txt_file_button.py` — `4d1c4734c1ce8138fb5235f01d4d62add8411aede165a8dea8ea02260fe0fcc5` (the P-02 documentation was corrected **to match** this file; the file was not changed)
- `tests/test_callback_ref_retraction_handlers.py` — `0cb8c06f77c6e4952d45ac7b20c1baea9e480ec3bf84fb5006f958c53a093083`
- All five other untracked reports

`git diff --numstat` (cumulative vs `4ddcc5c7`), with this task's contribution isolated:

| File | Before task | After task | This task |
|---|---|---|---|
| `bot/handlers.py` | +163 / −33 | +177 / −33 | **+14 / −0** |
| `tests/test_automatic_conversation_refresh.py` | +1384 / −3 | +1443 / −3 | **+59 / −0** |
| `bot/refresh.py` | +165 / −39 | +165 / −39 | 0 (restored) |
| `bot/db.py` | +39 / −0 | +39 / −0 | 0 |
| `bot/keyboards.py` | +45 / −1 | +45 / −1 | 0 |
| `tests/test_reply_txt_file_button.py` | +154 / −9 | +154 / −9 | 0 |

`_ref_issuer` cleanup remains **deferred** and was not performed. `bot/handlers.py:317`
still defines it; `Callable` at `:15` is still used only by its annotation.

---

## 8. Git inventory — before / after

| Check | Baseline | Final | Match |
|---|---|---|---|
| Branch | `main` | `main` | ✅ |
| HEAD | `4ddcc5c7…` | `4ddcc5c7…` | ✅ |
| Staged | 0 | **0** | ✅ |
| Deleted | 0 | **0** | ✅ |
| Modified | 6 | **6** | ✅ |
| Untracked | 7 | **8** (this report added) | expected |
| Ignored | 12 | **12** | ✅ |

The six modified files are the same six as at baseline; the untracked set is the same
seven plus this report. Nothing else moved.

---

## 9. Mutation restoration — explicit confirmation

| Mutation | File | Applied | Result | Restored | Verification |
|---|---|---|---|---|---|
| M1 scope-wide delete | `bot/refresh.py` | yes | 1 failed, 4 passed | yes | `cmp` identical, SHA-256 `74bc2d8f…97f0`, 0 `MUTATION` markers |
| M2 conversation-wide delete | `bot/refresh.py` | yes | 1 failed, 4 passed | yes | `cmp` identical, SHA-256 `74bc2d8f…97f0`, 0 `MUTATION` markers |

**All temporary mutations were restored byte-for-byte.** Confirmed three ways: `cmp`
against the backup taken before any mutation, SHA-256 equality with the recorded
pre-task hash, and a repo-wide `grep -rn "MUTATION" bot/ tests/` whose only hits are the
pre-existing `tests/_mutation_harness.py` `MUTATIONS` list — no residue from this task.

No other file was ever mutated.

---

## 10. Safety compliance

No commit, push, fetch, staging, branch creation or switching, PR, merge, rebase,
cherry-pick, CI run, GitHub action, deployment, production call, live Telegram/OpenHands
request, secret access, `git reset`, `git clean`, force operation, stash, broad deletion,
or `git add .` / `git add -A` was performed. All pre-existing modified, untracked and
ignored files were preserved. `.openhands/`, `.venv/`, `.coverage` and `.pytest_cache`
were not modified or deleted. Temporary artifacts were confined to `/tmp/p03/` and the
pre-existing read-only `/root/.codebuddy/artifact/…` snapshots.

---

## 11. Remaining limitations and follow-up

1. **P-03 pins a boundary, not a schema guarantee.** The distinction between "this
   delivery's ref" and "an earlier delivery's ref" exists only in the `issued` list. The
   test now guards the behaviour, but a future change that stops populating `issued`
   correctly would still be caught only indirectly. No schema change is proposed here.
2. **Ambiguous delivery still retains refs** — by contract. A timeout or cancellation
   after the request was sent may leave a ref live until the 1,800 s TTL. Deliberate and
   unchanged.
3. **`_ref_issuer` dead code remains.** `bot/handlers.py:317` plus `Callable` at `:15`.
   Removal still requires a separate, narrowly authorised cleanup task.
4. **`pycodestyle` unavailable** — PEP 8 conformance of the new test is asserted by
   inspection only, not by a linter.
5. **The broad suite is not green** because of the sandbox global `credential.helper`.
   E5 (CI) cannot be claimed until that is resolved or the test is made environment-aware.
6. **Documentation consistency has no automated guard.** No test reads the WP-2 reports,
   so a future contradiction of the §8.6 kind would not fail the suite. This was reported
   as P-06 by the preceding review and remains open.
7. **Findings are not "independently closed".** They are addressed locally and evidenced
   by tests and mutations; a genuinely independent reviewer must re-derive §2–§4.
8. **Notion «قائمة» not updated** — no Notion connector is available in this environment
   (`~/.codebuddy/.mcp.json` declares only `scheduler-assistant` and `space-library`). The
   ChatGPT-side workflow is expected to record this report.

---

## 12. Status separation

| Layer | Status | Basis |
|---|---|---|
| Local implementation | **`DONE_LOCAL`** | P-01, P-02, P-03 addressed and evidenced |
| Test verification | **PASS (local, with 1 known environmental failure)** | 6 focused suites rc=0; broad 4429 passed / 1 failed / 1 skipped reported as-is |
| Independent review (E6) | **NOT ESTABLISHED** | Executor-authored remediation |
| Owner acceptance (E7) | **NOT GRANTED** | Decisions in §11 remain open |
| CI (E5) | **NOT RUN** | Local execution only |
| Publication (E8) | **NOT DONE** | Nothing committed, pushed or published |
| Aggregate WP-2 | **OPEN** | Explicitly not closed |

**WP-2 MUST REMAIN OPEN.**
