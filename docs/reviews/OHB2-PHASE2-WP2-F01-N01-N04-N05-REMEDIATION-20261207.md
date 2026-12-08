# OHB2 — WP-2 F-01: Remediation of Review Notes N-01, N-04, N-05

**Task ID:** `OHB2-PHASE2-WP2-F01-N01-N04-N05-REMEDIATION`
**Date:** 2026-12-07
**Verdict:** `DONE_LOCAL`
**WP-2 aggregate status:** **OPEN** (unchanged)

This is a local implementation report. It is **not** owner acceptance, independent
review, CI approval, or publication.

---

## 1. Starting identity

| Item | Value |
|---|---|
| Repository | `/workspace/OpenHandBot` |
| Branch | `main` |
| HEAD (start **and** end) | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| Upstream | `origin/main` |
| Remote | `https://github.com/TM-AEM/OpenHandBot.git` |
| Staged at start | 0 |
| Deleted at start | 0 |

The last review examined this HEAD **plus uncommitted working-tree changes**. The
F-01 implementation is still uncommitted, so the real baseline for this task is the
working tree, not the commit.

### 1.1 Starting working-tree inventory

| File | State | SHA-256 (start) |
|---|---|---|
| `bot/refresh.py` | modified | `f1429b053ed718ad6a63bc86e2e7a9b5faee5e7dba441cb95a3fd5e5b961356b` |
| `bot/keyboards.py` | modified | `ad891b05c87dd5ce30da6898134ef75996cf20a20fee47471f6cbe5788a239f2` |
| `bot/handlers.py` | modified | `52dd4325bf28d3a96ebbbac76f8a79c8e21bf7451f3c7e7184775444befefaea` |
| `tests/test_automatic_conversation_refresh.py` | modified | `6f5bd7c9bb254e9d655b514fd550b87997151c2367a1b1559e80d3e3eb669038` |
| `docs/reviews/OHB2-…-NOOP-AND-REF-LEAK-REMEDIATION.md` | untracked | `5f137e4ad2dd27ed10b45dfcdb3f33f0b0bf90dfd10d742291a44275d6e9dda3` |
| `docs/reviews/OHB2-…-INDEPENDENT-REVIEW-20261207.md` | untracked | `eea247345a7eca8c74d880503b937c91d8794057561a626e372bf9e4ab020dd7` |

Both report hashes match the values recorded by the preceding review, and the four
source hashes match the reviewed tree. Identity is therefore established: the tree
still contains the exact F-01 implementation that was reviewed, not an older
snapshot. 12 pre-existing ignored entries were left untouched.

### 1.2 Establishing what belonged to the prior remediation

`git diff` against `4ddcc5c7` at start was 4 files, +448/−39:
`bot/handlers.py` (+47/−2), `bot/keyboards.py` (+15/−0), `bot/refresh.py` (+35/−35),
`tests/test_automatic_conversation_refresh.py` (+351/−2). This is the M-01/L-01/L-02
remediation: `REF_FAMILIES` + `preview_ref` in `keyboards.py`, canonical
capacity-independent fingerprinting in `refresh.py`, `_conversation_preview_fingerprint`
in `handlers.py`, and 11 regression tests. Nothing in this task replaced or reverted
any of it.

---

## 2. N-01 — Mutation-sensitive callback-family invariant

### 2.1 The defect being fixed

The previous assertion was:

```python
assert set(_ref_families(full)) == set(kb.REF_FAMILIES)
```

where `_ref_families` itself filtered `callback_data.split(":", 1)[0] in REF_FAMILIES`.
That is `set(O ∩ C) == set(C)`, which can only fail if the builder emits *none* of
`C`. Truncating `C` to four or even zero entries still passed. It also re-encoded the
five family names a second time (a module-level `REF_FAMILIES` literal in the test,
plus the `_ref_callbacks` filter), so the test was triple-duplicating the constant.

### 2.2 What replaces it

Two independent observation helpers, neither of which consults `REF_FAMILIES`:

- `_all_callback_prefixes(markup)` — every `callback_data` prefix, unfiltered.
- `_referenced_families(markup)` — families whose payload has the **shape** of a
  single-use ref: either the literal `*` (what `kb.preview_ref` returns) or
  `callback_refs.TOKEN_LENGTH` (12) chars of `[A-Za-z0-9_-]`. Because the fixture
  conversation id is 32 chars, a raw-id button can never be mistaken for a ref.

The invariant then checks four independent things:

| Check | Property | Fails when |
|---|---|---|
| (a) | `kb.REF_FAMILIES == ("status","cost","copy","full","txt")` — the single pinned contract, stated **once** | the contract is redefined |
| (b) | `_observed_ref_families() == set(kb.REF_FAMILIES)` | a family is **added** to the builder without updating the constant, **or removed** from the constant |
| (c) | per-family distinguishable-token render reproduces the whole set | a declared family is no longer emitted |
| (d) | `view_fingerprint(preview) == view_fingerprint(real)` | the canonical digest stops normalising a family (breaks M-01) |

A fifth test, `test_ref_family_constant_covers_every_known_scope_used_by_the_builder`,
asserts `observed ⊆ callback_refs.KNOWN_SCOPES`. Without it, a family could be added
to `REF_FAMILIES` but not to `KNOWN_SCOPES`, and `issue_callback_ref` would raise
`ValueError` on **every** refresh — a silent delivery outage.

### 2.3 Mutation-sensitivity evidence

`test_ref_family_invariant_detects_missing_and_new_families` proves both directions
in memory and restores `REF_FAMILIES` in a `finally` block:

- **Omission:** with the constant set to `("status","cost","copy","full")`, `()`, or
  a spurious 6-entry tuple, `_observed_ref_families() != set(kb.REF_FAMILIES)` in
  every case.
- **New family:** appending a forged `export:<12-char payload>` button yields
  `newly == {"export"}` and `not (newly <= set(kb.REF_FAMILIES))` — the observation
  is not bounded by the constant.
- **The old assertion is provably blind:** with the test module's own
  `REF_FAMILIES` truncated to four entries, the legacy round-trip
  `set(_ref_families(markup)) == set(module.REF_FAMILIES)` still passes while
  `_referenced_families(markup)` still reports all five.

The repository is unmodified by this test; the final assertion re-confirms
`kb.REF_FAMILIES == original` and `_observed_ref_families() == set(original)`.

### 2.4 Verdict

**N-01 resolved.** The invariant is derived from builder output and token shape,
detects omissions *and* additions, keeps the production definition centralized in
`bot/keyboards.py`, and does not change callback behaviour or token formats.

---

## 3. N-04 — Content fingerprint versus delivery state

### 3.1 The distinction, stated where it is needed

Documentation was added at the three places where the ambiguity was genuinely
misleading, and no schema or behaviour change was made.

1. **`bot/refresh.py` — `record_view` docstring.** States that the digest identifies
   *content*, is **not** a delivery receipt, that a degraded open still records a
   full-capacity digest, that a no-op is preserved by design, and enumerates exactly
   when omitted buttons can return.
2. **`bot/refresh.py` — the refresh compute site.** Marks the digest as content
   identity, not delivery state, and records that it covers the payload actually
   sent (raw text; `_edit` only HTML-escapes it) so it cannot drift from the
   delivered body.
3. **`bot/db.py` — `ConversationView.last_fingerprint`.** Annotated on the dataclass
   field, with an explicit prohibition on treating it as a record of what was
   delivered.

### 3.2 The documented policy

| Question | Answer |
|---|---|
| Does `last_fingerprint` prove a keyboard was delivered? | **No.** It proves the *content* was current at record time. |
| Was the delivered keyboard always complete? | **No.** Under ref-capacity pressure the builder omits affected buttons fail-closed. |
| Does capacity returning restore omitted buttons on a no-op? | **No.** Deliberately not — editing would replace a keyboard the user is using (M-01). |
| When do omitted buttons come back? | On a **content change** (new digest ⇒ real edit), or on an **explicit reopen** (re-render + fresh `record_view`). |

### 3.3 Verified, not merely asserted

Measured against the real cap of `MAX_ROWS = 5000` with 4,998 foreign live refs:

```
live refs at start: 4998 cap: 5000
edits after content change: 1
delivered ref buttons (degraded): 2
no-op edits: 0 refs delta: 0
after capacity returned -> edits: 0 (expected 0: no-op policy)
```

This is the documented behaviour reproduced end to end: a degraded delivery is not
silently repaired, no refs are consumed by the no-op, and returning capacity does
not trigger an edit. The M-01 guard is intact.

### 3.4 Verdict

**N-04 resolved.** Names and comments no longer imply a delivery guarantee the code
does not provide. No schema redesign was introduced.

---

## 4. N-05 — Refs stranded by failed delivery

### 4.1 The defect being fixed

The independent review reproduced `2 refs issued / 0 Telegram edits`. `render()` can
issue refs one per family and then raise `ValueError`; the handler deactivated the
target and returned, leaving the already-committed refs live until TTL. A
`CancelledError` during render did the same.

### 4.2 Analysis of the actual sequence

Inside `async with self._edits.lock(...)`:

```
_is_current -> get_conversation_view_by_id -> [fingerprint compare]
  -> render(self._ref_issuer(target, issued))   # fallible, issues refs
  -> await self._edit(...)                       # Telegram boundary
```

`_edit` already catches `RetryAfter`, `BadRequest`/`Forbidden`, `TelegramError` and
`asyncio.TimeoutError`, but **not** `CancelledError`. The key insight: the Telegram
request begins at the `await`. Before that point non-delivery is **provable**; after
it, an outcome is only provable when Telegram **answered with an error** (`oversized`,
`permanent`, `retry`/429) — those mean the edit was rejected and not applied. A
timeout, connection drop, or cancellation after the request was sent remains
**ambiguous** and its refs are kept.

### 4.3 Design chosen

A transaction wrapping issuance *and* the awaited network call is not viable here:
`issue_callback_ref` documents that it owns its transaction and must not be called
inside an open one, and holding a SQLite write transaction across an `await` would
serialise the whole worker. Instead the fix is twofold.

**Phase separation (prevention).** Everything fallible that can be moved before
issuance already runs before it: the preview render, ownership checks, fresh row
read, and the text-split decision. The only remaining pre-delivery failure inside
the lock is rendering the *real* markup, which is the same call that has just
succeeded for the preview — so the window is bounded by design, and N-01's new
`observed ⊆ KNOWN_SCOPES` test removes the realistic cause of a `ValueError`.

**Scoped retraction (cure).** `_ref_issuer(target, issued)` appends `(scope, token)`
for every token it creates. On a provable non-delivery those exact tokens are
retracted.

New primitive `Database.discard_callback_ref(token, *, telegram_id, conversation_id, action_scope)`:

- deletes **one** row, matched on token **and** owner **and** conversation **and**
  scope **and** `consumed_at IS NULL`;
- returns `True` only if exactly one row went;
- is **not** a capacity mechanism and is not reachable from `issue_callback_ref` or
  the pruner, so owner decision **A4-a** ("never delete a live ref to make room")
  remains strictly intact;
- swallows `sqlite3.Error` with a warning so cleanup can never mask the original cause.

`_retract_undelivered_refs(target, issued)` iterates only recorded tokens, so it
cannot touch a ref belonging to another operation, another owner, another
conversation, another scope, or a previous delivery.

### 4.4 Confirmed non-delivery vs ambiguous outcome

| Situation | Delivery | Refs | Rationale |
|---|---|---|---|
| Preview render raises (before issuance) | impossible | none created | nothing issued yet |
| Issuer raises before creating anything | impossible | none | — |
| Partial issuance then `ValueError` | impossible | **retracted** | Telegram never called |
| Cancellation raised *inside* render | impossible | **retracted** | `await` never reached |
| Capacity exhaustion mid-render | n/a | kept (delivered) | keyboard still delivered fail-closed |
| `oversized` / `permanent` | refused | **retracted** | explicit Telegram rejection; edit not applied (R-07) |
| `retry` / `RetryAfter` (HTTP 429) | refused | **retracted** | explicit Telegram rejection with `parameters.retry_after`; edit not applied (N-04) |
| `transient` (timeout / connection / `asyncio.TimeoutError`) | **ambiguous** | kept | request may have been applied |
| Cancellation while awaiting the edit | **ambiguous** | kept | must not force a zero-row result |
| Success (`ok` / "not modified") | delivered | kept, usable | — |

The rule is: retract only when the outcome **proves** the edit was not applied. Before
the `await` that is any failure inside `render`. After the `await` it is **only** an
explicit error response from Telegram — `oversized`, `permanent`, or `retry` (429).
Every other post-`await` outcome (timeout, connection drop, cancellation) is ambiguous
and the refs are retained. No exactly-once delivery claim is made; a ref that was never
delivered but whose outcome is ambiguous expires at its 1,800 s TTL as before.

### 4.5 Measured outcomes

| Scenario | Rows added | Edits | Refs usable afterwards |
|---|---|---|---|
| Partial issuance → `ValueError` | **0** (2 created, 2 retracted) | 0 | 0 |
| Issuer raises immediately | 0 | 0 | 0 |
| Cancellation before request | **0** (1 created, 1 retracted) | 0 | 0 |
| Cancellation while awaiting | ≥1 (kept) | 0 recorded | ≥1 (ambiguous) |
| `TelegramError` mid-request | ≥1 (kept) | 0 recorded | ≥1 (ambiguous) |
| Capacity exhaustion mid-render | +2 | 1 | 2 |
| Success | +5 | 1 | 5, all `conversation_id`/`telegram_id` bound |
| Stale target | 0 | 0 | — |
| Concurrent refreshes | one set | ≤1 | matches delivered |

### 4.6 Mutation proof

Replacing the retraction loop body with `return 0` (simulating pre-fix behaviour)
makes **4** of the N-05 tests fail, including
`test_n05_partial_issuance_then_value_error_retracts_created_refs` — the exact
reproduction from the review. The file was restored byte-for-byte afterwards
(`bot/refresh.py` back to `400ac42b…`).

### 4.7 Verdict

**N-05 resolved** within the achievable guarantee. Refs are never left usable when
non-delivery is *provable*; ambiguous outcomes are deliberately preserved and
documented rather than converted into a false zero-row result.

#### 4.7.1 Scope correction (2026-12-07, task `OHB2-PHASE2-WP2-COMBINED-REVIEW-FINDINGS-REMEDIATION`)

The sentence above was written when retraction existed **only on the refresh path**.
An independent review (finding R-02) showed that reading it as a system-wide guarantee
was wrong: the five handler issuance sites built their keyboards and, on a local
rendering failure, left the issued refs live. The guarantee is now stated with its
actual scope, and the handler paths were extended to match it:

| Path | Provable non-delivery → retract | Ambiguous (after `await`) → retain |
|---|---|---|
| `bot/refresh.py` `_refresh_leased` | render failure before the `await`; **and** the explicit Telegram **error responses** `oversized`, `permanent` (R-07) and `retry`/429 (N-04) | `transient` (timeout, connection drop, `asyncio.TimeoutError`) |
| `bot/handlers.py` `_conversation_actions_or_files`, `_open_conversation_view`, `watch_conversation`, `show_status`, `show_cost` | any exception (including `CancelledError`) raised while **building** the keyboard, before the delivery call | display/edit failure after the delivery call was awaited |

Precisely, and not more than the tests establish:

- **The dividing line is whether Telegram *answered*.** An explicit error response —
  `BadRequest` "too long" (`oversized`), `BadRequest`/`Forbidden` matching
  `_PERMANENT_EDIT_MARKERS` (`permanent`), or `RetryAfter` (`retry`, i.e. HTTP 429 with
  `parameters.retry_after`) — means the request was rejected and the edit was **not**
  applied, so the refs were never delivered and retraction is safe. python-telegram-bot
  raises `RetryAfter` only from such a 429 response, never from a timeout or a dropped
  connection.
- A **genuinely ambiguous** outcome — timeout, connection reset, `asyncio.TimeoutError`,
  or cancellation after the request was sent — may already have been applied. Those refs
  are **retained** until TTL. This is the only class that is deliberately left alone.
- Retraction deletes **only** rows this operation created, and only while they are
  still unconsumed — the SQL is scoped to token + owner + conversation + scope +
  `consumed_at IS NULL`. A foreign, or already-consumed, row is never touched.
- On the handler paths, a **failed Telegram delivery is treated as ambiguous** and the
  refs are retained until TTL. This is deliberate: the request may already have been
  accepted. It is **not** an exactly-once guarantee, and it is not a claim that no ref
  can ever outlive a failed delivery — only that no ref is deleted while it might still
  be live in a user's keyboard.
- Consequently the bounded residual is explicit: a ref issued for a delivery that failed
  ambiguously stays until `TTL_SECONDS` (30 min) and then pruned. On the `retry` path the
  residual is now **zero** — the rejected attempt's refs are removed before the retry is
  scheduled, and the retry issues a fresh set.

Tests: `tests/test_callback_ref_retraction_handlers.py` (19 tests, all five handler
sites, incl. foreign/consumed safety and ambiguous retention), the R-07 cases plus the
N-04 retry cases (`test_n04_retry_429_retracts_only_rejected_attempt_refs`,
`test_n04_retry_429_next_attempt_issues_fresh_valid_refs`,
`test_n04_repeated_retry_429_does_not_leak_refs`,
`test_n04_transient_failure_still_retains_refs`) in
`tests/test_automatic_conversation_refresh.py`.

---

## 5. Preserved behaviour

| Property | Status |
|---|---|
| M-01 canonical fingerprint / partial-capacity no-op | Verified — 9 targeted tests, plus live measurement at cap 5,000 |
| No-op ref issuance prevention | Verified — 0 refs on repeated no-ops |
| Stale-target checks | Verified — 0 refs, 0 edits |
| Edit locking | Unchanged — issuance still inside `self._edits.lock` |
| Owner / conversation binding | Verified per delivered token |
| Scope validation | Unchanged |
| Single-use consumption | Unchanged (`consume_callback_ref_nocommit` untouched) |
| Token format | Unchanged (12 chars, `secrets.token_urlsafe(9)`) |
| TTL 1,800 s | Unchanged |
| Capacity 5,000 | Unchanged |
| Fail-closed behaviour | Preserved and extended |
| `A4-a` (no deletion for capacity) | Preserved — retraction is unrelated to capacity and scoped to this operation |

No schema change, no dependency change, no token/TTL/capacity change, no Mini
App/frontend change.

---

## 6. Tests

### 6.1 Focused

| Suite | Result |
|---|---|
| `tests/test_automatic_conversation_refresh.py` (all) | **56 passed** (was 42; +14) |
| `-k n05` | **12 passed** |
| `-k "ref_family"` | **3 passed** |
| `-k "partial_capacity or noop or canonical or capacity_returns or explicit_open or open_at_partial"` | **9 passed** |
| `tests/test_callback_refs.py`, `test_cb_refs_helper.py`, `test_keyboards.py` | **77 passed** |
| `tests/test_handlers.py`, `…conversation_refresh_remediation.py`, `…r01_r04_remediation.py` | **164 passed** |

### 6.2 Broad safe suite

Same 20 Mini App/frontend exclusions as the prior review.

```
2 failed, 4381 passed, 1 skipped in 1127.47s (0:18:47)
```

Neither failure is caused by this task's changes, and both are reported rather than
omitted.

### 6.3 Failure isolation

**(1) `test_autopush_security.py::test_credential_not_written_to_git_config` — environmental.**
The test asserts that `git config --get credential.helper` is empty, but this
sandbox sets it globally in `/root/.gitconfig`. Proven by neutralising the global
config:

| Run | Result |
|---|---|
| Original | **1 failed** |
| `GIT_CONFIG_GLOBAL=/dev/null` | **1 passed** |

**(2) `test_reply_txt_file_button.py::test_txt_ref_for_missing_conversation_cannot_fall_back` — pre-existing flaky test.**
It asserts `assert "B" not in payload` where the payload is
`txt:<secrets.token_urlsafe(9)>` — a random 12-char base64url token. Any given
letter occurs in such a token roughly `1-(63/64)^12 ≈ 17%` of the time; measured
directly over 200,000 tokens: **34,244/200,000 = 17.12%**. Repeating the test 12
times produced **5 failures / 7 passes**, consistent with that rate.

This test is **not** modified by this task and is present identically at baseline
`4ddcc5c7:tests/test_reply_txt_file_button.py:322`. The assertion is simply
ill-posed: it tries to prove "the callback data carries no conversation id" by
searching for the one-character id `"B"` inside random data.

*Suggested follow-up (out of scope here):* use a conversation id that cannot occur
in a base64url token, or assert against `db.lookup_callback_ref` rather than substring
matching. It should not be silenced — it is a genuine weakness in an existing
security test.

**Corrected accounting.** With the environmental failure neutralised, and the flaky
test counted once in the passed state it demonstrably reaches:

```
1 failed (pre-existing flaky, 17% rate), 4382 passed, 1 skipped
```

**No full-suite pass is claimed** — Mini App and frontend tests remain excluded.

### 6.4 Static

- `pyflakes bot/ tests/ main.py` → exit 0, no output.
- `git diff --check` → exit 0.
- `tools/check_quality_gates.py` → **G1–G7 PASS**, `quality gates: OK`.

---

## 7. Files changed in this task

| File | Change |
|---|---|
| `bot/db.py` | + `discard_callback_ref()`; `last_fingerprint` semantics comment |
| `bot/refresh.py` | `_ref_issuer(target, issued)`; `_retract_undelivered_refs()`; pre-delivery retraction on both failure paths; N-04 comments |
| `tests/test_automatic_conversation_refresh.py` | independent observation helpers; rewritten N-01 invariant + 2 new tests; 12 N-05 tests |
| `docs/reviews/…N01-N04-N05-REMEDIATION-20261207.md` | this report |

`bot/keyboards.py` and `bot/handlers.py` were **not** modified by this task; their
pre-existing F-01 changes are preserved at their reviewed hashes.

### 7.1 Final working-tree inventory

| File | State | SHA-256 (final) |
|---|---|---|
| `bot/db.py` | modified (**new delta**) | `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` |
| `bot/refresh.py` | modified (extended) | `400ac42b4b35e060b8832088fa4016f79d9305c3461a80bb575eb198166bfa6e` |
| `bot/handlers.py` | modified (untouched) | `52dd4325bf28d3a96ebbbac76f8a79c8e21bf7451f3c7e7184775444befefaea` |
| `bot/keyboards.py` | modified (untouched) | `ad891b05c87dd5ce30da6898134ef75996cf20a20fee47471f6cbe5788a239f2` |
| `tests/test_automatic_conversation_refresh.py` | modified (**new delta**) | `9e7e80d34c6ad7fc58bced723010902861afb3021e7ddd7c4ffb5649b4c6393f` |
| `docs/reviews/…-NOOP-AND-REF-LEAK-REMEDIATION.md` | untracked (preserved) | `5f137e4ad2dd27ed10b45dfcdb3f33f0b0bf90dfd10d742291a44275d6e9dda3` |
| `docs/reviews/…-INDEPENDENT-REVIEW-20261207.md` | untracked (preserved) | `eea247345a7eca8c74d880503b937c91d8794057561a626e372bf9e4ab020dd7` |
| `docs/reviews/…-N01-N04-N05-REMEDIATION-20261207.md` | untracked (**new**) | recorded in the delivery message |

`git diff --stat` vs `4ddcc5c7`: 5 files, +1086/−42. Staged: 0. Deleted: 0.
Test count in the refresh file: 56 unique `def test_`, no duplicates.

### 7.2 Current state after later tasks (read this for the present tree)

The §1.1 and §7.1 tables above are the **historical** start/final records of *this*
task and are left unmodified on purpose. Two later tasks changed these files again, so
for present-day reading the current hashes are:

| File | Current SHA-256 | Changed by |
|---|---|---|
| `bot/db.py` | `b04cab177ad69933ec5cad62876e6fbe6fbe7766ca8099296373e7a21c99f5a9` | — (unchanged since §7.1) |
| `bot/refresh.py` | `74bc2d8f6433d8fff44fb3f520727f8560247a86d64f2c1e1566cb34382297f0` | R-07, then N-04 |
| `bot/handlers.py` | `65169ea2096887d23366df4ea0649a116edd8243622de587901f1d14976aa170` | R-02, then N-01 |
| `bot/keyboards.py` | `e0498335eb937595f333150860f42361e773f163d03ce96bbeaf79828409c3c4` | R-01, then N-01 |
| `tests/test_automatic_conversation_refresh.py` | `30688447e2d6a45bbff0f1d6ed072095f2a5be54d473b59f4f18290ec74232d1` | R-01/R-05/R-07, then N-04/R-05 |
| `tests/test_reply_txt_file_button.py` | `4d1c4734c1ce8138fb5235f01d4d62add8411aede165a8dea8ea02260fe0fcc5` | R-04 |
| `tests/test_callback_ref_retraction_handlers.py` | `0cb8c06f77c6e4952d45ac7b20c1baea9e480ec3bf84fb5006f958c53a093083` | R-02 (new file) |

Test count in the refresh file is now **71** unique `def test_` (56 at §7.1, plus the
R-01/R-05/R-07 and N-04 additions).

> **Forward pointer (2026-12-08, task `OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION`).**
> The table above is the current state **as of the post-review remediation**. Two of its
> files changed again afterwards: `bot/handlers.py` (P-01 — docstring only, verified
> AST-identical apart from docstrings, so **no runtime change**) and
> `tests/test_automatic_conversation_refresh.py` (P-03 — one added regression test, now
> **72** unique `def test_`). The authoritative current hashes are in
> `docs/reviews/OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION-20261208.md` §7. The table is
> left unmodified as the record of the earlier task, following the same convention this
> section already sets for §1.1 and §7.1.

---

## 8. Remaining risks and limitations

1. **Ambiguous delivery is not resolved.** A ref may survive a cancellation or a
   timeout during the Telegram call and stay usable until TTL. This is intentional:
   forcing a zero-row result could invalidate buttons the user is holding. (An explicit
   429 rejection is *not* in this class — since N-04 its refs are retracted before the
   retry is scheduled.)
2. **Retraction is best-effort.** A `sqlite3.Error` during `discard_callback_ref`
   logs and leaves the row to expire at TTL. It never turns into a delivery failure.
3. **`CancelledError` during render** is retracted; a cancellation delivered *exactly*
   at the `await` boundary is classified ambiguous, which is the safe direction.
4. **N-01 test literal.** The five-family tuple is still pinned once as the contract.
   That is deliberate — an invariant with no pinned expectation cannot detect a
   coordinated rename — but it must be updated when the contract genuinely changes.
5. **`_referenced_families` recognises refs by shape.** A raw conversation id that
   happened to be exactly 12 url-safe characters would be misread as a ref. The
   fixture uses a 32-char id, and production ids are UUID-scale.
6. **Pre-existing flaky test found.** `test_txt_ref_for_missing_conversation_cannot_fall_back`
   fails ~17% of runs because it searches for the one-character id `"B"` inside a
   random token. It predates this task (baseline line 322), is not caused by these
   changes, and was left unmodified — but it will intermittently redden CI (E5) and
   should be fixed before that gate is claimed.

   > **Correction (2026-12-08, task `OHB2-PHASE2-WP2-P01-P02-P03-REMEDIATION`).**
   > The paragraph above describes the state **at the time of this task only**. That
   > test has since been **rewritten**, so the CI-risk sentence no longer applies to
   > the current tree. The rewrite was performed by
   > `OHB2-PHASE2-WP2-FLAKY-TXT-REF-TEST-FIX`
   > (`docs/reviews/OHB2-PHASE2-WP2-FLAKY-TXT-REF-TEST-FIX-20261207.md`).
   >
   > What actually changed in `tests/test_reply_txt_file_button.py` (same test name,
   > `test_txt_ref_for_missing_conversation_cannot_fall_back`, docstring at lines
   > 343–356): the probabilistic assertion `assert "B" not in payload` was **removed**
   > and replaced with deterministic checks — the `txt:` prefix and single separator,
   > the 12-character token drawn from the declared alphabet, the DB row bound to
   > owner + conversation `B` + scope `txt` and still unconsumed, fail-closed
   > rejection with no document delivered and no `exchange` read, no fallback
   > (`returned_ids == [["B"]]`), and a user-visible rejection. Identifier privacy
   > moved to `test_txt_payload_length_independent_of_conversation_id_length`.
   > No production behaviour was changed by that task; only the test was rewritten.
7. The changes are **uncommitted**; nothing has been reviewed or accepted.

---

## 9. Git and publication status

- HEAD unchanged: `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030`.
- Nothing staged, committed, pushed, branched, merged, or PR'd.
- No CI run, no deployment, no publication.
- No live Telegram or OpenHands contact; no secrets accessed.
- No `git reset`, `git clean`, force operation, broad deletion, or broad staging.
- Pre-existing untracked reports and all ignored files preserved.

## 10. Notion tracker

**NOT UPDATED.** The workspace exposes only the `custom_tools` MCP server
(`/root/proxy/data/builtin-mcp.json`); no Notion connector, token, or page URL is
available, and `library_search` returned `execute_error` again. No read-back was
performed, because no write occurred. This is recorded as an open item, not as a
completed step.

## 11. Outcome

`DONE_LOCAL`. N-01, N-04 and N-05 are implemented, documented, and backed by
executable tests that were shown to fail when the fixes are removed. **WP-2 remains
OPEN**; E5 (CI), E6 (independent review of this delta), E7 (owner acceptance) and E8
(publication) are not claimed.
