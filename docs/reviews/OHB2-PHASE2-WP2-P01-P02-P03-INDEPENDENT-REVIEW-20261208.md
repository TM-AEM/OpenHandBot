# OHB2-PHASE2-WP2 — P-01 / P-02 / P-03 Independent Review

**Task ID:** `OHB2-PHASE2-WP2-P01-P02-P03-INDEPENDENT-REVIEW`
**Date:** 2026-12-08
**Reviewer:** OpenHands agent (separate conversation / runtime; see §2)
**Verdict:** **`PARTIAL`** — P-03 is resolved and verified; P-01 and P-02 each retain a
small documentation defect that must be corrected before they can be closed.
**WP-2 status:** **OPEN** — this is E6 review only. It is not owner acceptance (E7), CI
(E5) or publication (E8).

---

## 1. Scope and pinned target

Reviewed artefacts (current workspace state):

| # | Finding | Artefact | Current SHA-256 |
|---|---|---|---|
| 1 | P-01 | `bot/handlers.py` | `b9470bc507e6c9e86eec5656f0df2892ebbf50fee3b5f35f2e5c69d2d90dfc08` |
| 2 | P-02 | `docs/reviews/OHB2-PHASE2-WP2-F01-N01-N04-N05-REMEDIATION-20261207.md` | `22724939d672f6246dbb043ca17d4a445892f4b0ab09eab12784c1ba3134cb61` |
| 3 | P-03 | `tests/test_automatic_conversation_refresh.py` | `32e1a1dcc57b08b935d1494fcfbc5613ef7be14659fe50558decdef722468d7c` |
| — | report | `docs/reviews/OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION-20261208.md` | `2da5c95db70324a25a01b894639f01a3cde4d30e5bce0f8e69b79d355d316416` |

The remediation report SHA-256 matches the expected value exactly:
`2da5c95db70324a25a01b894639f01a3cde4d30e5bce0f8e69b79d355d316416`.

Untouched-by-this-task files were re-hashed and match the values the remediation report
records as "verified untouched":

- `bot/db.py` `b04cab17…f5a9`
- `bot/refresh.py` `74bc2d8f…97f0`
- `bot/keyboards.py` `e0498335…c3c4`
- `tests/test_reply_txt_file_button.py` `4d1c4734…fcc5`
- `tests/test_callback_ref_retraction_handlers.py` `0cb8c06f…3083`

---

## 2. Independence and environment (E6 basis)

- **Implementer identity (from evidence):** the remediation report references
  `/root/.codebuddy/artifact/…`, `CODEBUDDY_MCP_CONFIG`, `~/.codebuddy/.mcp.json` and a
  project `.venv` (`§2.4`, `§5.2`, `§6`, `§10` of the remediation report). The work was
  produced by a CodeBuddy agent in a different runtime.
- **Reviewer identity:** OpenHands agent, fresh conversation started 2026-12-08 06:18,
  workspace `/workspace/project/OpenHandBot`, `/usr/local/bin/python` (no `.venv`), repo
  freshly cloned at `a86a0e1`. I did not author, implement, or previously review these
  changes. There is no authorship or edit of the reviewed artefacts in this session.
- **Read-only scope:** the reviewed files were not modified. The only write against the
  repo is a temporary mutation of `bot/refresh.py` to reproduce the reported mutation
  tests; it was restored byte-for-byte and verified (§6.3). The only new artefact is this
  review report.
- **Residual limitation:** identity separation is established from strong environmental
  evidence (different agent tool, different runtime, different Python environment, fresh
  clone, no authorship in-session), not from a cryptographic attestation. It is genuine,
  not self-review.

---

## 3. Baseline identity — expected vs actual

| Field | Expected | Actual | Result |
|---|---|---|---|
| Repository | `TM-AEM/OpenHandBot` | `TM-AEM/OpenHandBot` | ✅ |
| Workspace | `/workspace/OpenHandBot` (or designated) | `/workspace/project/OpenHandBot` | ⚠️ path differs; designated workspace |
| Branch | `main` | `openhands-workspace-3DwvjRmI24WzyXpwy4PVND` (`== main == a86a0e1`) | ⚠️ workspace branch |
| HEAD | `4ddcc5c7…4030` | `a86a0e198e15926ba0a3c87cd86b7ddc55c11005` (parent `4ddcc5c7…`) | ⚠️ one sync commit ahead |
| Modified | 6 | 0 (clean) | ⚠️ normalized into a commit |
| Untracked | 8 | 0 (clean) | ⚠️ normalized into a commit |
| Staged / deleted | 0 / 0 | 0 / 0 | ✅ |
| Report SHA-256 | `2da5c95d…6416` | `2da5c95d…6416` | ✅ |

**Discrepancy analysis (no repair or normalization performed).** The working tree is clean
because the pre-task uncommitted remediation was committed as
`a86a0e1 chore(wp2): commit uncommitted WP-2 remediation work for sync`. The parent is the
expected baseline `4ddcc5c7…`. `git diff --name-status 4ddcc5c a86a0e1` yields exactly
6 modified files plus 8 added files (the 7 pre-existing untracked items plus this task's
report), which is precisely the expected post-remediation inventory. The remediation
report's own `§1.1`/`§8` recorded "untracked 7 → 8", i.e. 7 pre-existing + the new report,
which matches. **Content is intact, so a safe read-only review is possible.** `git cat-file`
shows the pre-task blob hashes are not present in the object database, and the reflog shows
a fresh clone (no intermediate commit), so the pre-task snapshots are not recoverable
(see FIND-04).

---

## 4. Evidence classes used

- **E0** source inspection of current files and call sites.
- **E1** static: `python -m pyflakes` (clean, rc=0); AST inspection of the `_IssuedRefs`
  docstring.
- **E3** focused pytest: exact commands and exit codes in §6.
- **E6** this independent review.

No E4/E5/E7/E8 is claimed. The broad-suite figure is not reproduced here (see §7).

---

## 5. Findings

### FIND-01 — LOW — P-01 docstring cites a non-existent function (BLOCKS P-01 closure)

`bot/handlers.py:343` (inside the `_IssuedRefs` docstring) says:

> «تصنيف `_is_transient_telegram_error` الموجود في الملف ده بيخصّ إعادة محاولة دفعات الـoutbox …»

Translation: "the `_is_transient_telegram_error` classifier **present in this file**
concerns outbox batch retry …".

- `grep -rn "_is_transient_telegram_error" . --include=*.py` returns **one** hit:
  `bot/handlers.py:343` — the docstring itself. No such function exists.
- The actual classifier is `_is_transient_operational_error` (`bot/handlers.py:913`), used
  by `_classify_failure` (`bot/handlers.py:970`, call at `:991`). Its docstring confirms the
  OHB2-WP-04 batch-retry role.
- The remediation report repeats the wrong name at `§2.2` (line 84:
  "belongs to `_is_transient_telegram_error`").

**Impact.** The *substance* of the paragraph is correct — the classifier governs outbox
batch retry and is not wired to `retract()` — but the named symbol is false. P-01's purpose
was to make this docstring accurate; a reader grepping the cited name finds nothing. This
directly fails the acceptance criterion "documentation accurately describes the actual
lifecycle".

**Disposition: REQUIRED FIX.** Replace `_is_transient_telegram_error` with
`_is_transient_operational_error` in `bot/handlers.py:343` and remediation report `§2.2`.

### FIND-02 — LOW — P-02 forward pointer targets the wrong section (BLOCKS P-02 closure)

N-05 report `§7.2`, lines 476–477:

> "The authoritative current hashes are in
> `docs/reviews/OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION-20261208.md` §8."

- Remediation report `§8` (line 415) is **"Git inventory — before / after"** — it contains
  no file hashes.
- The authoritative hashes are in `§7` (line 381) **"Changed files and hashes"**.
- The remediation report repeats the same error at `§3.3` (line 178: "directs the reader to
  §8 of this report for authoritative hashes").

**Impact.** The forward pointer was added specifically so a reader would not rely on the
stale `§7.2` hash table. Pointing to `§8` sends that reader to a section with no hashes, so
the pointer fails its purpose.

**Disposition: REQUIRED FIX.** Change `§8` → `§7` in the N-05 `§7.2` pointer and in
remediation report `§3.3`.

### FIND-03 — INFO/LOW — P-02 amendment line range is off by two

N-05 report `§8.6` correction, lines 514–515: "docstring at lines **343–354**".

- The actual docstring is `tests/test_reply_txt_file_button.py:343–356` (closing `"""` at
  line 356).
- Remediation report `§3.2` cites ":342-354", which likewise does not cover the full
  docstring.

**Impact.** Cosmetic; the substantive description of the rewrite is accurate (see §6.2).
**Disposition: OPTIONAL FIX.** Correct to `343–356`.

### FIND-04 — INFO (limitation, not a defect) — P-01 "documentation-only / AST-identical" is not byte-verifiable here

- The pre-task file (`65169ea2…a170`) is not in git: `git cat-file -t 65169ea2…` →
  "Not a valid object name"; the reflog shows a fresh clone at `a86a0e1` with no
  intermediate commit.
- I could not reconstruct it: removing any single contiguous block of 1–24 lines from the
  current file never reproduces the recorded before-hash, so the change was not a pure
  contiguous insertion (contradicting a literal "+14 / −0" reading of `§7`).
- What *is* verifiable: the changed text is the class docstring
  (`ast.get_docstring(_IssuedRefs)` present, 1522 chars); the class's executable methods
  (`__init__`, `issue`, `retract`) and the `_issued_refs` context manager implement exactly
  what the docstring claims (§6.1); and all retraction/handler tests pass (§6.4). No
  behavioural regression is evidenced.

**Impact.** The "documentation-only, AST-identical" claim is consistent with inspection but
is **not independently reproduced byte-for-byte**. This is a review limitation, not a proven
defect. No action required for correctness; the remediation report's exact `+14 / −0`
numstat should not be cited as independently confirmed.

### FIND-05 — INFO — baseline state was normalized by a sync commit

See §3. The content matches the expected post-remediation inventory, but the state is now a
commit (`a86a0e1`) rather than "HEAD `4ddcc5c` + 6 modified + 8 untracked". Recorded, not
repaired.

---

## 6. Verification detail

### 6.1 P-01 — `_IssuedRefs` docstring accuracy

The docstring (`bot/handlers.py:330–355`) makes these claims; each was checked against the
code independently of the remediation report:

| Claim | Evidence | Result |
|---|---|---|
| `retract()` has exactly one call site | `grep -rn "\.retract()" bot/` → only `bot/handlers.py:402` | ✅ |
| That call is inside `_issued_refs` `except BaseException` | `bot/handlers.py:389–403` | ✅ |
| The guarded block is always *before* the Telegram `await` | five sites: `:472`, `:1661`, `:2106`, `:2304`, `:2356`; each `with` block wraps only `kb.conversation_actions(...)` (+ sync fingerprint at `:1661`) and closes before `_display_conversation_view` / `_safe_edit` / `_edit_or_send` | ✅ |
| Delete predicate is `token + owner + conversation + scope + consumed_at IS NULL` | `Database.discard_callback_ref` (`bot/db.py:10668`), SQL at `:10692` | ✅ |
| No schema column distinguishes deliveries | `callback_refs` schema (`bot/db.py:1819`) has no delivery id | ✅ |
| `_retract_undelivered_refs` retracts post-`await` on `oversized`/`permanent`/`RetryAfter` | `bot/refresh.py:360`; call sites `:543, :550, :563, :571, :581`; `_edit` returns `"retry"` for `RetryAfter` at `:741` | ✅ |
| `RetryAfter` in handlers is the outbox classifier, not the ref lifecycle | classifier is `_is_transient_operational_error` (`bot/handlers.py:913`), used at `:991` | ✅ **substance**, but the cited name is wrong → FIND-01 |

So the lifecycle description is accurate **except** the function name in FIND-01.

### 6.2 P-02 — N-05 `§8.6` and `§7.2` edits

- **Historical text preserved.** `§8` item 6 (the flaky-test paragraph) is intact; the
  dated correction is an added blockquote beneath it (`:506–526`), not a rewrite of the
  original.
- **Amendment accuracy.** Against `tests/test_reply_txt_file_button.py`:
  - same test name `test_txt_ref_for_missing_conversation_cannot_fall_back` at `:342`; ✅
  - the probabilistic `assert "B" not in payload` is gone from the body (only referenced in
    docstrings at `:345` and `:452`); ✅
  - deterministic checks present: `txt:` prefix + single separator (`:362–363`), 12-char
    token from the declared alphabet (`:364–367`), DB row bound to owner + conversation `B`
    + scope `txt` and unconsumed (`:370–375`), no document / no `exchange` / one `conv`
    lookup (`:380–385`), no fallback `returned_ids == [["B"]]` (`:388`), user-visible
    rejection and no success edit (`:393–396`); ✅
  - identifier privacy moved to `test_txt_payload_length_independent_of_conversation_id_length`
    (`:447`); ✅
  - "No production behaviour was changed by that task; only the test was rewritten" —
    consistent with `tests/test_reply_txt_file_button.py` and `bot/*` being outside this
    task's edits. ✅
- **`§7.2` pointer.** The pointer text is present (`:471–479`) and correctly notes that
  `bot/handlers.py` and `tests/test_automatic_conversation_refresh.py` changed again and
  that the test count is now 72. But it directs the reader to `§8` instead of `§7`
  (FIND-02), and the line range in `§8.6` is off by two (FIND-03).
- **Test count.** `grep -o "def test_…" | sort -u | wc -l` = **72** ✅ (was 71 per `§7.2`).

### 6.3 P-03 — regression test

`tests/test_automatic_conversation_refresh.py:2098–2154`.

- **Real production path.** `make_service` (`:107`) builds a real `Database` and a real
  `ConversationRefreshService`; only the OpenHands client (`FakeClient`) and Telegram
  transport (`FakeBot`) are doubles. `_refresh` (`:860`) calls the real
  `service.refresh`; `_reference_payloads` (`:1422`) parses the real serialised
  `InlineKeyboardMarkup`; `_issued_tokens` (`:1325`) reads real rows; `_consume` (`:1996`)
  writes `consumed_at` in the real DB. Not mock-only.
- **Distinctions exercised.** (a) earlier delivery: a real successful `service.refresh`
  yields 4 live refs (`:2111–2114`); (b) a consumed ref in the same conversation and a
  foreign-conversation ref (`:2117–2119`); (c) the rejected attempt's 4 new refs, driven by
  a content change + `RetryAfter(3)` (`:2125–2128`). Baseline is 6 (`:2121–2122`).
- **Assertions.** Set equality `live == earlier ∪ {consumed, foreign}` (`:2133`) plus
  `count == baseline` (`:2131`) catch over- and under-retraction and wrong-token retraction;
  each earlier token is re-checked live/unconsumed/scope/conversation/owner (`:2136–2143`);
  consumed and foreign survive (`:2144–2145`).
- **Retry / fresh refs.** After clearing the error, the retry succeeds (`:2148–2150`), yields
  4 fresh tokens (`:2151–2152`), reuses none of the earlier tokens (`:2153`), and restores
  `count == baseline + 4` (`:2154`).
- **Determinism.** No timing or random assertions; `tmp_path` isolation; `CID = "a"*32` so
  `open:CID` cannot be misread by `_reference_payloads` (payload length 12 filter). The test
  cannot fail for an unrelated transport reason.

**Mutation reproduction (my own runs, exact results):**

| Mutation | Change | Result | New test? |
|---|---|---|---|
| M1 (scope-wide) | delete all unconsumed rows for owner + conversation + **scope** | `1 failed, 4 passed, 69 deselected`, `assert 2 == 6` | only the new test fails ✅ |
| M2 (conversation-wide) | delete all unconsumed rows for owner + **conversation** | `1 failed, 4 passed, 69 deselected`, `assert 2 == 6` | only the new test fails ✅ |
| M0 (extra, no-op retract) | `if False and discard_callback_ref(...)` | `4 failed, 1 passed, 69 deselected` | new test + 3 pre-existing N-04 tests fail ✅ |

M1 and M2 match the remediation report exactly (`assert 2 == 6`, only the new test fails).
M0 confirms the test also catches the opposite regression (retracting nothing).

**Restoration.** After every mutation: `cp -p` from a pre-mutation backup, `cmp` identical,
SHA-256 back to `74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0`,
`grep -c MUTATION_REVIEW bot/refresh.py` = 0, and `git status --porcelain` empty. No
modification was left behind.

### 6.4 Test results (this environment)

All runs: `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider …`.

| Command (abbreviated) | Result | rc |
|---|---|---|
| `… test_n04_retry_429_preserves_earlier_delivery_refs_same_conversation` | 1 passed | 0 |
| `tests/test_automatic_conversation_refresh.py -k n04` (baseline) | 5 passed, 69 deselected | 0 |
| same, under M1 | 1 failed, 4 passed, 69 deselected | 1 |
| same, under M2 | 1 failed, 4 passed, 69 deselected | 1 |
| same, under M0 | 4 failed, 1 passed, 69 deselected | 1 |
| same, after restore | 5 passed, 69 deselected | 0 |
| `tests/test_callback_ref_retraction_handlers.py` | 19 passed | 0 |
| `tests/test_reply_txt_file_button.py tests/test_callback_refs.py tests/test_cb_refs_helper.py` | 93 passed | 0 |
| `tests/test_handlers.py tests/test_keyboards.py` | 157 passed | 0 |
| `tests/test_automatic_conversation_refresh.py tests/test_automatic_conversation_refresh_remediation.py` | 98 passed | 0 |
| `tests/test_autopush_security.py::test_credential_not_written_to_git_config` | 1 passed | 0 |

These focused counts match the remediation report's `§5.1` exactly (1 / 5 / 98 / 19 / 93 /
157). `pyflakes` on the seven files is clean (rc=0).

---

## 7. Not verified / limitations

1. **Broad suite not re-run.** The reported `4429 passed, 1 failed, 1 skipped` was not
   reproduced here (it took ~24 minutes in the implementer's environment). Marked
   **UNVERIFIED**.
2. **Known failure is environmental.** In this sandbox `git config --global --get
   credential.helper` is unset and `test_credential_not_written_to_git_config` **passes**.
   This is consistent with the report's claim that the single failure is caused by a
   sandbox-global `credential.helper` and is unrelated to the changes.
3. **Pre-task snapshots unavailable** (FIND-04): the byte-exact before-hashes (`65169ea2…`,
   `30688447…`, `51ae6eb6…`) are not in the object database, so the "AST-identical" and
   exact numstat claims cannot be independently reproduced.
4. **Original finding text not cross-checked.** The external independent-review report with
   hash `e9b36111…` (which raised P-01/P-02/P-03) is not in this workspace; the findings were
   reviewed from the remediation report's description.
5. **`§1.3` rate-limit-resume claim** (no partial changes on resume) is unverifiable — no
   logs exist in this clone.
6. **Ignored-file count** (`12` in the implementer's report vs `0` in this fresh clone) is an
   environment difference, not a defect.

---

## 8. Disposition summary

| Finding | Severity | Disposition | Closable? |
|---|---|---|---|
| **P-01** — `_IssuedRefs` docstring corrected | — | Accurate **except** FIND-01 (wrong function name) | **NO** — fix FIND-01 |
| **P-02** — N-05 `§8.6` correction / `§7.2` pointer | — | Historical text preserved; amendment accurate; pointer targets wrong section (FIND-02), line range off (FIND-03) | **NO** — fix FIND-02 (FIND-03 optional) |
| **P-03** — same-conversation regression test | — | Real path, deterministic, mutation-sensitive (M1/M2/M0) | **YES** |
| FIND-01 | LOW | Required: `_is_transient_telegram_error` → `_is_transient_operational_error` | — |
| FIND-02 | LOW | Required: `§8` → `§7` in two places | — |
| FIND-03 | INFO/LOW | Optional: `343–354` → `343–356` | — |
| FIND-04 | INFO | Limitation only; do not cite exact numstat as verified | — |
| FIND-05 | INFO | Baseline normalized by sync commit; content intact | — |

**Conclusion.** The evidence supports closing **P-03**. It does **not** support closing
**P-01** or **P-02** as delivered: each needs one small, low-risk documentation correction
(FIND-01, FIND-02). After those two one-line fixes (and, optionally, FIND-03), the
remediation can be re-reviewed for closure.

---

## 9. Status separation

| Layer | Status | Basis |
|---|---|---|
| P-03 remediation | **RESOLVED (E6)** | §6.3, §6.4 |
| P-01 remediation | **PARTIAL** | lifecycle description accurate; FIND-01 open |
| P-02 remediation | **PARTIAL** | amendment accurate; FIND-02/FIND-03 open |
| E5 (CI) | **NOT RUN** | local only |
| E6 (this review) | **PERFORMED** | §2 |
| E7 (owner acceptance) | **NOT GRANTED** | — |
| E8 (publication) | **NOT DONE** | — |
| Aggregate WP-2 | **OPEN** | — |

**WP-2 MUST REMAIN OPEN.**
