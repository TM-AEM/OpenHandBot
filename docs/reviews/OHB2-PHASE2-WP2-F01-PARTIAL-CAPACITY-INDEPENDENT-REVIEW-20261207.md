# OHB2 Phase 2 WP-2 F-01 — Partial-Capacity No-op and Ref-Leak Remediation
## Independent Review

- **Task ID:** `OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-REMEDIATION-INDEPENDENT-REVIEW`
- **Date:** 2026-12-07
- **Reviewer:** Code Reviewer (independent review agent, separate context from the implementer)
- **Verdict:** **`PASS_WITH_NOTES`**
- **Status claimed by this review:** `E6-CANDIDATE` — methodology and evidence are independent, but independence is not *externally attested* (see §11)
- **WP-2 aggregate:** **OPEN** — not `DONE`

---

## 1. Reviewed revision and working-tree state

| Field | Value |
|---|---|
| Repository | `/workspace/OpenHandBot` |
| Remote | `https://github.com/TM-AEM/OpenHandBot.git` |
| Branch | `main` |
| HEAD | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` |
| `origin/main` | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` (ahead/behind `0 0` after `git fetch`) |
| Reviewed state | HEAD **plus uncommitted working-tree changes** |
| Staged | 0 |
| Deleted | 0 |
| Modified | 4 (`bot/handlers.py`, `bot/keyboards.py`, `bot/refresh.py`, `tests/test_automatic_conversation_refresh.py`) |
| Untracked | 1 (`docs/reviews/…-REMEDIATION.md`) |

The remediation is **not committed**. The reviewed artifact is therefore the working tree at
HEAD `4ddcc5c7`, not any commit. `git fetch origin` was run read-only and confirmed `origin/main`
has not advanced; there is no newer upstream state to prefer over this tree.

**Conclusion: source identity is established.** The tree contains the remediation, not the earlier
F-01 implementation (§2).

## 2. Integrity audit

### 2.1 Supplied report hash

| Artifact | Supplied SHA-256 | Measured SHA-256 | Match |
|---|---|---|---|
| `docs/reviews/OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-NOOP-AND-REF-LEAK-REMEDIATION.md` | `5f137e4ad2dd27ed10b45dfdcb3f33f0b0bf90dfd10d742291a44275d6e9dda3` | `5f137e4ad2dd27ed10b45dfdcb3f33f0b0bf90dfd10d742291a44275d6e9dda3` | **exact** |

### 2.2 Reviewed file hashes

| File | SHA-256 | Lines |
|---|---|---|
| `bot/refresh.py` | `f1429b053ed718ad6a63bc86e2e7a9b5faee5e7dba441cb95a3fd5e5b961356b` | — |
| `bot/keyboards.py` | `ad891b05c87dd5ce30da6898134ef75996cf20a20fee47471f6cbe5788a239f2` | — |
| `bot/handlers.py` | `52dd4325bf28d3a96ebbbac76f8a79c8e21bf7451f3c7e7184775444befefaea` | — |
| `tests/test_automatic_conversation_refresh.py` | `6f5bd7c9bb254e9d655b514fd550b87997151c2367a1b1559e80d3e3eb669038` | 1134 |

### 2.3 Diff against the authorized baseline

```
 bot/handlers.py                              |  49 +++-
 bot/keyboards.py                             |  15 ++
 bot/refresh.py                               |  70 +++---
 tests/test_automatic_conversation_refresh.py | 353 ++++++++++++++++++++++++++-
 4 files changed, 448 insertions(+), 39 deletions(-)
```

`47/2`, `15/0`, `35/35`, `351/2` (added/removed) respectively. No schema, dependency,
configuration, Mini App, or frontend file is in the diff.

### 2.4 Proof that this is the *later* remediation, not the earlier F-01 implementation

Verified by grepping the **baseline commit** (`git show 4ddcc5c7:<file>`):

| Marker | At baseline `4ddcc5c7` | In reviewed tree |
|---|---|---|
| `_REF_FAMILIES` in `bot/refresh.py` | present (line 69) | **absent** |
| `kb.REF_FAMILIES` consumed by `refresh` | absent | **present** (`bot/refresh.py:85`) |
| `REF_FAMILIES` in `bot/keyboards.py` | absent | **present** (`:17`) |
| `preview_ref` in `bot/keyboards.py` | absent | **present** (`:20`) |
| `record_view(..., fingerprint=)` | absent | **present** (`bot/refresh.py:176`) |
| `_conversation_preview_fingerprint` in handlers | absent | **present** (`bot/handlers.py:498`) |
| post-issuance fingerprint re-comparison | present (`:440-445`) | **removed** |

The reviewed tree is materially different from, and strictly later than, the baseline.

## 3. M-01 — Canonical fingerprint and partial-capacity no-op

### 3.1 Design verification

| Requirement | Evidence | Verdict |
|---|---|---|
| Fingerprint independent of capacity-degraded markup | `bot/refresh.py:405-416` computes `fingerprint` from `render(kb.preview_ref)` **before** the lock and never recomputes it from real markup | PASS |
| Canonical fingerprint represents full keyboard shape | `kb.preview_ref` returns `"*"`, and `_fingerprint_keyboard` rewrites every `family:<token>` → `family:*`; preview and real renders therefore normalise identically | PASS |
| Refresh and explicit open persist compatible fingerprints | `record_view(fingerprint=...)`; `bot/handlers.py:498-522` `_conversation_preview_fingerprint` reuses `kb.preview_ref`, `files_cb`, `mini_app_url` and the *same* `text` | PASS |
| Unchanged refresh after degraded delivery: no refs, no edit, no button loss | §3.3 measurement | PASS |
| Correct at full / partial / zero capacity | §3.3 cases A–D | PASS |
| Capacity-return after degraded delivery causes no unintended no-op edit | case D: `edits=0` | PASS |

**Parity check (independent).** `_conversation_preview_fingerprint(text, cid, watched, …)` was
compared against `view_fingerprint(text, kb.conversation_actions(..., refs=kb.preview_ref))` over
`has_reply × reply_cut × mini_app_url × files_cb` (12 combinations): **0 mismatches**. The two
fingerprint producers agree exactly.

### 3.2 Fingerprint-equivalence matrix (independent)

36 combinations of `watched × has_reply × reply_cut × mini_app_url × token`:

- preview digest == real-ref digest in **36/36** cases (`all_equal: true`);
- observed family sets: `[cost,status]`, `[copy,cost,status,txt]`, `[copy,cost,full,status,txt]`
  — exactly the three legitimate keyboard shapes.

A non-canonical token value would break equality, so this is a real invariant rather than a
tautology.

### 3.3 Capacity-boundary measurements (independent harness, real 5,000 cap)

Measured with a review-owned harness (`probe.py`, §12) using `callback_refs.MAX_ROWS == 5000` —
**not** a reduced cap. Telegram edits, persisted digests, DB row counts and delivered keyboard
payloads were inspected directly; no mock return values or log lines were relied upon.

| # | Scenario | Baseline `4ddcc5c7` | Reviewed tree |
|---|---|---|---|
| **A** | change at cap−2, then 3 unchanged refreshes | refs `4→5000`, then edits during no-ops **`[1,0,0]`**, `keyboard_unchanged: false`, `callbacks_unchanged: false`, `working_buttons_preserved: false` | `edits_during_noops **`[0,0,0]`**`, `keyboard_unchanged: true`, `callbacks_unchanged: true`, `working_buttons_preserved: true` |
| **B** | exactly one slot free → `[copy]` delivered, then 2 no-ops | `edits_added: **1**`, `buttons_unchanged: false` | `edits_added: **0**`, `buttons_unchanged: true` |
| **C** | zero capacity → `[]` families, 4 non-ref buttons, then 2 no-ops | `edits_added: 0` | `edits_added: 0`, unchanged |
| **D** | capacity returns (prune 5000→0) after degraded delivery | `edits_after_capacity_return: **1**`, refs `0→4`, `buttons_unchanged: **false**` | `edits_after_capacity_return: **0**`, refs stay `0`, `buttons_unchanged: **true**` |
| **E** | explicit open at partial capacity, then unchanged refresh | `TypeError: record_view() got an unexpected keyword argument 'fingerprint'` | `stored_equals_canonical: true`, `edits: 0`, `refs_added: 0` |

Case A baseline detail — precisely the reported M-01 failure: after a degraded delivery with
`families=['copy','txt']`, the next unchanged refresh performed **one Telegram edit** and the
delivered keyboard changed (`baseline_edit_changed: true`), i.e. working buttons were replaced.
In the reviewed tree the same sequence performs **zero** edits and the delivered buttons survive.

Case E baseline is instructive: the capability did not exist at all, so an explicit open at
partial capacity could not record a canonical digest.

**M-01 verdict: FIXED.** The failure is reproducible at the production cap on the baseline and
absent in the reviewed tree, and the fix is a state-modelling correction (content digest instead of
accidental rendering outcome) rather than a capacity workaround.

## 4. L-01 — Ref issuance and no-edit decisions

### 4.1 Ordering

`bot/refresh.py:417-459`: lock → `_is_current` → fresh row read → canonical comparison →
`render(self._ref_issuer(target))` → `_edit`. The former post-issuance
`if fingerprint != current.last_fingerprint` gate is gone, so **the specific defect reported as
L-01** — issue refs, then discover the content is unchanged, then skip the edit — is closed.

### 4.1b Correction after adversarial audit — `_edit` is *not* unconditionally reached

An independent adversarial pass (separate agent, §11) challenged the implementer's and this
reviewer's framing that "once refs are issued the edit is unconditional"
(`bot/refresh.py:436-439`). That claim is **too strong**. Two exit points remain between issuance
and a delivered edit:

| Exit | Location | Ref state | Reachability |
|---|---|---|---|
| `except ValueError: self._deactivate(...); return` | `bot/refresh.py:443-445` | families issued **before** the raising one are stranded | requires `issue_callback_ref` to raise `ValueError` (unknown scope / cid 1–64), i.e. an out-of-contract `refs` callable or a scope added to `conversation_actions` but not to `callback_refs.KNOWN_SCOPES` |
| `asyncio.CancelledError` at `await self._edit(...)` | `bot/refresh.py:446` | all issued refs stranded | `CancelledError` is not in `_edit`'s `except` list (`bot/refresh.py:614-626`) and is re-raised by the outer handler (`:477-478`) |

**Measured** (adversarial probe with a `refs` callable that succeeds twice then raises
`ValueError`): `refs issued: 2, telegram edits: 0` — two persistent, undelivered rows.

Both paths are narrow and neither is a regression (the baseline behaves identically), so this does
**not** change the L-01 verdict. It does mean the "unconditional edit" invariant should be read as
"unconditional for every `_edit` outcome", not as a structural guarantee — see **N-05**.

### 4.2 Measured issuance behaviour

| Path | Refs issued | Telegram edits | Verdict |
|---|---|---|---|
| no-op refresh (cases A–D) | **0** | **0** | PASS |
| stale target (lock-time supersede) | **0** | 1 (the legitimate content change) | PASS |
| concurrent finish before lock (row already has canonical digest) | **0** | **0** | PASS |
| content change | exactly the issuable families | 1 | PASS |
| partial ref issuance failure | only issuable families; refused families omitted fail-closed | 1 | PASS |
| all five families `status/cost/copy/full/txt` | covered by the 36-case matrix | — | PASS |

### 4.3 Stranded refs after a failed Telegram edit

Measured per outcome (refs before `4`, after `8`):

| Edit outcome | Refs issued, not delivered | Consumed | Assessment |
|---|---|---|---|
| `RetryAfter` | 4 | 0 | **expected fail-closed** — retry re-issues; rows expire at TTL |
| transient `BadRequest` | 4 | 0 | **expected fail-closed** |
| oversized (`Message is too long`) | 4 | 0 | **expected fail-closed** |
| permanent (`Message to edit not found`) | 4 | 0 | **expected** — target deactivated |
| `Message is not modified` | 4 | 0 | **theoretical residual** (see N-02) |

These numbers are **identical on the baseline**, i.e. this behaviour is neither introduced nor
worsened by the remediation. `issue_callback_ref` commits per token by design, so no transaction can
span a keyboard render and a Telegram call; the only alternatives are (a) do not issue until after a
successful edit — impossible, since the markup *is* the payload — or (b) roll back on failure, which
would require a schema/transaction redesign explicitly out of scope. Bounded at five rows per failed
attempt and 1,800 s TTL, this is fail-closed, not a leak.

**L-01 verdict: FIXED for the reported defect** (refs issued where no edit follows *by design of the
no-op comparison*). The edit-failure residue and the two narrow issuance-then-return paths (§4.1b)
are pre-existing, bounded, and documented by the implementer in §8.1/§8.3.

## 5. L-02 — Single authoritative family definition

### 5.1 Structure

| Check | Result |
|---|---|
| `REF_FAMILIES` defined once | `bot/keyboards.py:17` only |
| `refresh` consumes the authoritative definition | `for family in kb.REF_FAMILIES` (`bot/refresh.py:85`) |
| Private duplicate removed | `_REF_FAMILIES` absent from `bot/refresh.py` (baseline had it at `:69`) |
| `preview_ref` co-located with the definition | `bot/keyboards.py:20` |

### 5.2 Is the invariant test real?

The new test `test_ref_family_definition_is_single_source_of_truth` contains three assertions, and
they are **not** of equal strength:

1. `not hasattr(refresh_module, "_REF_FAMILIES")` — **genuine**, structural, cannot be satisfied by
   a shared list.
2. `set(_ref_families(full)) == set(kb.REF_FAMILIES)` — **self-referential**: `_ref_families` filters
   by the same `REF_FAMILIES` constant, so this passes for *any* value of the constant, including an
   incomplete one. It asserts essentially `set(f ∩ C) == set(C)`.
3. `view_fingerprint("نص", full) == view_fingerprint("نص", real)` — **genuine** and load-bearing.

Mutation probe (in-memory, repo untouched): with `REF_FAMILIES` truncated to four families,
assertion 2 still **passes** while assertion 3 **fails** (`False`) — so the test as a whole does
fails, but only because of the fingerprint assertion. A synthetic new family (`export:<token>`)
appended to the keyboard is **not** normalised (`unknown-family tokens normalised? False`) and is
caught by assertion 3.

**Assessment.** The design does prevent future family omissions, but the guarantee rests on
assertion 3, not on the family-set equality. The duplicated literal in the *test file*
(`REF_FAMILIES = (…)` at `tests/test_automatic_conversation_refresh.py:565`) is a filtered helper,
not a competing source of truth, but it re-encodes the same five literals a third time.

**L-02 verdict: FIXED** (one authoritative definition, consumed by production). Noted as **N-01**.

## 6. Regression and security review

| Concern | Assessment |
|---|---|
| Callback ownership / conversation binding | `_ref_issuer` still binds `target.conversation_id` + `target.telegram_id`; unchanged |
| Scope validation | `issue_callback_ref` still rejects unknown scopes via `callback_refs.is_known_scope`; unchanged |
| Single-use consumption | `consume_callback_ref_nocommit` untouched |
| Token format | 12 chars / 72 bits; `preview_ref` tokens are never persisted or sent |
| TTL 1,800 s | `callback_refs.TTL_SECONDS` untouched (only referenced) |
| Capacity 5,000 | `callback_refs.MAX_ROWS` untouched; verified `== 5000` during measurement |
| Issuance ordering / edit locking | ordering strengthened (§4.1); lock acquisition unchanged |
| Fail-closed behaviour | per-family omission retained; zero-capacity render keeps 4 non-ref buttons |
| Existing keyboard behaviour | 36-case matrix: only the three legitimate shapes occur |
| Explicit-open behaviour | canonical digest now passed; open at partial capacity no longer rewritten |
| Schema / token / TTL / capacity / unrelated behaviour | **no change** in the diff |

**Security note.** The preview markup contains `family:*` placeholders. It is created only inside
`refresh`/`_conversation_preview_fingerprint` and consumed only by `view_fingerprint`; it is never
passed to `edit_message_text`. `_edit` receives `render(self._ref_issuer(...))` exclusively. Verified
by reading both call paths.

**One residual risk to record:** the canonical digest now describes a keyboard the user may not
have received (a degraded delivery). That is intentional, but it means `last_fingerprint` is a
*content* version, not a *delivered-payload* version. Nothing in the code treats it as an
authorization token, so this is a documentation concern, not a security one.

## 7. Tests and verification

All commands run from `/workspace/OpenHandBot` with the project venv (Python 3.11).

| Suite | Command (abridged) | Result |
|---|---|---|
| Refresh + ref + keyboard focus | `pytest -q tests/test_automatic_conversation_refresh.py tests/test_automatic_conversation_refresh_remediation.py tests/test_automatic_refresh_r01_r04_remediation.py tests/test_callback_refs.py tests/test_cb_refs_helper.py tests/test_keyboards.py` | **165 passed** in 39.49 s |
| Handler tests | `pytest -q tests/test_handlers.py` | **118 passed** in 37.09 s |
| Doc/quality-gate tests | `pytest -q tests/test_doc_code_parity.py tests/test_coverage_ratchet.py tests/test_export_removal.py` | **47 passed** in 0.96 s |
| Broad safe suite (20 Mini App/frontend ignores) | see §7.1 | **4368 passed, 1 failed, 1 skipped** in 1070.33 s |
| Collect-only, same ignores | `pytest --co -q …` | **4370 collected** |
| `pyflakes` | `python -m pyflakes bot/ tests/ main.py` | exit 0, clean |
| Whitespace | `git diff --check` | exit 0, clean |
| Quality gates | `python tools/check_quality_gates.py` | G1–G7 PASS, `quality gates: OK` |

### 7.1 Environmental failure — isolated, not silently omitted

```
FAILED tests/test_autopush_security.py::test_credential_not_written_to_git_config
E  assert '/usr/local/system/bin/git-credential-helper' == ''
```

**Root cause (reproduced):** `/root/.gitconfig` contains
`credential.helper=/usr/local/system/bin/git-credential-helper`
(source: `git config --list --show-origin`). The test asserts that *no* credential helper is
configured, which is a property of the reviewer's machine, not of the code under review.

| Run | Result |
|---|---|
| As-is | `1 failed` (0.11 s) |
| `GIT_CONFIG_GLOBAL=/dev/null` | **`1 passed`** (0.08 s) |

**Corrected broad result: 4369 passed, 1 skipped, 0 failed (4370 collected).**

The single skip is `tests/test_reaper_thread_affinity.py` (running as root makes `EACCES`
unreachable) — pre-existing and environmental.

### 7.2 Exclusions — explicitly not claimed

The 20 ignores below were applied, matching the established methodology:

`tests/_miniapp_helpers.py`, `tests/test_real_http_miniapp_download.py`,
`tests/test_miniapp_api.py`, `tests/test_miniapp_attachment_download_mt2.py`,
`tests/test_miniapp_config.py`, `tests/test_miniapp_cost.py`,
`tests/test_miniapp_creation_jobs.py`, `tests/test_miniapp_features.py`,
`tests/test_miniapp_files.py`, `tests/test_miniapp_full_reply.py`,
`tests/test_miniapp_http_journeys.py`, `tests/test_miniapp_inbox_manage.py`,
`tests/test_miniapp_inbox.py`, `tests/test_miniapp_initdata.py`,
`tests/test_miniapp_integration.py`, `tests/test_miniapp_operations.py`,
`tests/test_miniapp_ratelimit.py`, `tests/test_miniapp_reconcile.py`,
`tests/test_miniapp_session_persistence.py`, `tests/test_frontend_ops.py`.

**No full-suite pass is claimed.** Mini App and frontend are out of scope for this review, and the
frontend `node --test` target was not run (no frontend change).

## 8. Findings

### Prior findings

| ID | Severity | Status |
|---|---|---|
| **M-01** no-op edit and button loss at partial capacity | MEDIUM | **FIXED** — verified at the real 5,000 cap (§3.3) |
| **L-01** refs issued without a delivered edit | LOW | **FIXED** for the reported path; edit-failure residue pre-existing and bounded (§4.3) |
| **L-02** duplicated family list | LOW | **FIXED**; test-strength note below |

### New findings

**N-01 — 💭 nit — `LOW/INFO`: the L-02 family-set assertion is self-referential.**

`tests/test_automatic_conversation_refresh.py:1070,1075`:
`assert set(_ref_families(full)) == set(kb.REF_FAMILIES)` — `_ref_families` filters by
`REF_FAMILIES` (`:568-579`), so this cannot fail for an incomplete list. Empirically it passes for
`REF_FAMILIES` lengths 5, 4, 1 and 0. The real protection is the fingerprint-equality assertion on
line 1076, which *does* fail when the constant is truncated.

The same test also pins the literal a **second** time at `:1066`
(`assert kb.REF_FAMILIES == ("status","cost","copy","full","txt")`), so the five names are
re-encoded three times in total (builder, constant, test). This is deliberate as an
anti-accidental-change guard, but it means a legitimate sixth family requires three edits.

*Why it matters:* a future editor may "simplify" the fingerprint assertion away as redundant,
silently removing the only mutation-sensitive check while the tautological ones keep passing.
*Suggestion:* either drop the set-equality assertions as cosmetic, or make them non-circular by
deriving the expected families from a no-issuer render (`refs=None`), which is independent of
`REF_FAMILIES`.

**N-02 — 💭 nit — `LOW/INFO`: `"Message is not modified"` is treated as success after refs are issued.**

`bot/refresh.py:618-619` returns `("ok", None)` for "not modified", so in that branch four refs are
persisted without a keyboard change. The implementer records this as theoretically unreachable
(a canonical change implies different text or shape). I could not construct a reachable case, but
the reasoning depends on Telegram's exact notion of "modified", which is not contractual.
*Suggestion:* keep the row count in the remediation's limitation list (already done in §8.3 of the
implementation report) and, if this is ever hardened, compare the *delivered* payload rather than
the canonical one before concluding "not modified".

**N-03 — 💭 nit — `INFO`: a degraded delivery is never repaired by a no-op.**

After a capacity-degraded delivery, freed capacity does not restore the missing buttons until the
next content change or a reopen (measured: case D stays at `families=[]` with `edits=0`).
This is the direct consequence of the acceptance criterion (a no-op must not edit) and is the
correct trade-off, but operators should not read case D as "recovery". Already documented by the
implementer (§8.2); restated here because it is the one user-visible behaviour a reviewer of the
fix would most likely misread.

**N-04 — 💭 nit — `INFO`: `last_fingerprint` is now a content version, not a delivery version.**

For the explicit-open path `record_view(fingerprint=canonical)` coexists with a
`markup` that may be capacity-degraded. The stored digest therefore no longer describes the
delivered keyboard. No code path treats the digest as authoritative over "what the user has", so
this is safe, but the field's meaning has shifted; a one-line docstring on
`conversation_views.last_fingerprint` ("canonical content; not a record of the delivered payload")
would prevent future misuse.

**N-05 — 💭 nit — `LOW/INFO`: issuance is not atomic with the edit that consumes it.**

Raised by the adversarial audit and **confirmed by measurement** (§4.1b). `render(self._ref_issuer(target))`
persists each family in its own transaction; if `render` then raises `ValueError`
(`bot/refresh.py:443-445`) or the task is cancelled at the `await` on `bot/refresh.py:446`, the
already-issued rows are never delivered. Measured: `refs issued: 2, telegram edits: 0`.

*Why it matters:* the implementation report states "once refs are issued the edit is
unconditional" (§3.2 of the remediation report) and the code comment at `bot/refresh.py:436-439`
says the same. Both are true only for `_edit` *outcomes*. A reader relying on that comment would
not look for these exits.
*Suggestion:* soften the comment to "unconditional for every `_edit` outcome; issuance and delivery
are not atomic", and (optionally) wrap issuance so that a `ValueError` from a mid-render family
either rolls back the tokens issued in that render or is logged with the count. A full fix needs
the transaction redesign already declared out of scope.

## 9. Limitations and untested cases

1. **No live Telegram or OpenHands contact** — all transport is faked; Telegram's real
   "not modified" / size-limit semantics are unverified (N-02).
2. **No concurrency stress** — the stale-target and concurrent-finish paths were exercised
   deterministically (cooperative coordinator), not under real thread/async interleaving.
3. **Single-process only** — SQLite lease/CAS behaviour is not exercised across processes.
4. **Mini App, frontend and `node --test` not run** (out of scope).
5. **No CI, no owner acceptance (E7), no publication (E8).**
6. **Notion tracker could not be updated** (§10).
7. **Fingerprint cases at 5,000 rows are slow** (SQLite `COUNT(*)` per issuance); measurements are
   correct but not throughput-representative.

## 10. Notion tracker

The task requires updating the «قائمة» page and reading it back. **This was not performed.**

- `CODEBUDDY_MCP_CONFIG` (`/root/proxy/data/builtin-mcp.json`) exposes exactly one server,
  `custom_tools`. No Notion connector, MCP server, token, or page URL is reachable.
- `library_search` was called once more this session and again returned
  `execute_error: library service returned an invalid response`.

**The tracker was not updated and no read-back exists.** This is an open item, not a completed step.

## 11. Reviewer identity, environment and independence

- **Environment:** Ubuntu 22.04, Python 3.11 (project `.venv`), pytest with `pytest.ini`
  (`timeout=60`, warnings-as-errors), no network to Telegram/OpenHands, no git remote mutation.
- **Independence — genuine but not attested.**
  - Independent in *method*: the capacity measurements come from a review-owned harness (§12) that
    re-implements the fakes and inspects raw SQLite rows and serialised keyboard payloads, rather
    than trusting the implementation's assertions. Baseline behaviour was measured by extracting
    `git archive 4ddcc5c7` into `/tmp/base4dd` and running the *same* probe there, so before/after
    is a like-for-like comparison performed by the reviewer.
  - Independent in *authorship*: this reviewer did not write `bot/refresh.py`, `bot/keyboards.py`,
    `bot/handlers.py`, the regression tests, or the implementation report reviewed here.
  - **Not established:** there is no external attestation (separate identity, signing, or a third
    party) proving the reviewer is not the implementer's agent. Self-assessment cannot supply that.
    Per the task's instruction, the status is therefore reported as
    **`E6-CANDIDATE — INDEPENDENCE NOT ESTABLISHED`** in the formal sense, with the substantive
    independence described above.

### 11.1 Adversarial audit pass

A second, separately-instantiated agent was briefed to attack this review's conclusions against the
source, without being told which parts were weak. Outcome:

| Claim under audit | Audit verdict | Effect on this report |
|---|---|---|
| M-01 fixed | CONFIRMED | — |
| L-01 "refs always followed by `_edit`" | **REFUTED** | §4.1, §4.1b, N-05 added |
| N-01 self-referential assertion | CONFIRMED | second literal at `:1066` added |
| Preview markup never sent to Telegram | CONFIRMED | — |
| No missing keyboard family / builder | CONFIRMED | — |

Two audit details worth preserving:

1. **Fingerprint parity (§3.1) is empirically meaningful but structurally trivial.** Both producers
   ultimately call `view_fingerprint(text, render(kb.preview_ref))`, so "parity" is mostly by
   construction. The audit re-verified it across 32 combinations including the maximum fitting
   conversation id (54 chars, `bot/keyboards.py:72-79`), where `watch:`/`delete:` legitimately stay
   raw and identical on both sides. Treated as corroboration, not as independent proof.
2. **`_long_id_note` is fingerprinted only on the handler side** (`bot/handlers.py:1569`) and not in
   `refresh`. It is constant per `conversation_id`, and it returns `""` for every refreshable
   (fitting) id (`bot/handlers.py:1373-1374`), so the divergence is unreachable. Recorded, not a
   finding.

Production `conversation_actions` call sites were re-enumerated: `bot/handlers.py:394, 513, 1572,
2018, 2214, 2262, 2311, 2494, 2644, 2733` and `bot/refresh.py:395, 406`. `kb.preview_ref` appears
only at `bot/handlers.py:520` and `bot/refresh.py:406`, both consumed solely by `view_fingerprint`.

## 12. Reproducibility

Reviewer harness (outside the repository, never imported by project code):

- `/root/.codebuddy/artifact/…/review/probe.py` — 9 scenarios (A–I) against the reviewed tree.
- `/root/.codebuddy/artifact/…/review/probe_baseline.py` — same scenarios against `/tmp/base4dd`.
- The N-05 measurement (§4.1b) and the N-01 mutation probe were short in-memory snippets; both are
  described precisely enough to re-run verbatim.

Run with `PYTHONPATH=<tree>` and `cwd=<tree>` so `bot.*` resolves to the intended source
(verified via `bot.__file__`). All state lives in `tempfile.mkdtemp()` directories.

## 13. Git and operational safety

- No file in `/workspace/OpenHandBot` was modified, created inside the source tree, or deleted.
- Working-tree state after the review is **byte-identical** to before it: same 4 modified files,
  same 1 untracked report, 0 staged, HEAD still `4ddcc5c7`.
- No `git reset`, `git clean`, force operation, broad staging, branch, commit, push, PR, merge,
  deploy, CI run, or production/live service contact.
- The only git network operation was a read-only `git fetch origin` (no working-tree effect).
- No secret was read or printed. `.env` was not opened except to list key names via
  `.env.example`; no value was disclosed.

## 14. Verdict

| Finding | Severity | Verdict |
|---|---|---|
| **M-01** | MEDIUM | **FIXED** |
| **L-01** | LOW | **FIXED** (reported path); residual edit-failure and issuance-then-return behaviour pre-existing, bounded, documented (§4.1b, N-05) |
| **L-02** | LOW | **FIXED**; test-strength note N-01 |
| **N-01 … N-05** | INFO / LOW-INFO | non-blocking notes |

**Overall: `PASS_WITH_NOTES`.**

The remediation is correct, the regression tests are meaningful (one is partly tautological, N-01),
and the previously reported M-01 failure is reproducibly gone at the production cap of 5,000 while
the same harness still reproduces it on the baseline. Notes are informational and none block.

Aggregate WP-2 status remains **OPEN**. E5 (CI), E7 (owner acceptance) and E8 (publication) are not
claimed. E6 independence is formally **not established**; the substantive evidence is independent.

> **Note on this review's own first pass.** My initial draft asserted that issuance was
> *unconditionally* followed by `_edit`, mirroring the implementation report. An adversarial audit
> pass (§11) refuted that and I confirmed it by measurement (§4.1b). The verdict is unchanged, but
> the claim is corrected here rather than silently dropped, because a reviewer reproducing the
> implementer's framing without testing it is exactly the failure mode this review exists to prevent.

### Recommended next task

`OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-REMEDIATION-COMMIT-AND-E5` — commit the four modified files
plus the two untracked reports on a dedicated branch, run CI (E5), then hand the branch to the owner
for E7 acceptance. Before commit, optionally apply N-01 (non-circular family assertion), N-05
(comment correction) and the N-04 docstring — all low-risk and they keep the change set
self-documenting.

## 15. Reviewer report identity

| Field | Value |
|---|---|
| Path | `docs/reviews/OHB2-PHASE2-WP2-F01-PARTIAL-CAPACITY-INDEPENDENT-REVIEW-20261207.md` |
| SHA-256 | `see delivery message` |
| Reviewed revision | `4ddcc5c7fb1a77cacbd51d9c9f8c60ebba734030` + working tree (§1) |
