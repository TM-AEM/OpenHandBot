# OHB2-R7 WP-03 / D-05 — Provenance Recovery and Isolated Validation

**Task ID:** `OHB2-R7-WP03-D05-PROVENANCE-RECOVERY-AND-ISOLATED-VALIDATION`
**Date:** 2026-11-30
**Mode:** ISOLATED PROVENANCE RECOVERY / READ-ONLY on the original tree
**Verdict:** `BLOCKED`
**D-05 status:** `NOT CLOSED`
**FIND-02 status:** `NOT_MODIFIED` / `BLOCKED`

> This is **not** an independent review and **not** owner acceptance.
> No FIND-02 remediation was performed or authorized here.

---

## 1. Preflight baseline (original working tree)

| Item | Value |
|---|---|
| Repository | `/workspace/project/OpenHandBot` |
| Branch | `main` |
| HEAD | `1296e15399d077aa355b0a23ad87a263c847996a` |
| HEAD tree | `04f793b76f12284f75e2296429955074d1fed440` |
| `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 19 / 4 |
| Diffstat | `1527 insertions(+), 87 deletions(-)` |

Pre-existing dirty set (preserved, not touched): 19 modified tracked files, 4 untracked
(`docs/reviews/OHB2-F01-L2-…-REPORT.md`, `tests/test_f01_l2_legacy_null_recovery.py`,
`tests/test_f01_operator_recovery.py`, `tests/test_f02_f03_f05_f06_remediation.py`),
8 ignored (`.coverage`, `.pytest_cache/`, 6 × `__pycache__/`).

No branch switch, no checkout, no reset/clean/stash, no staging, no commit, no ref or
reflog mutation, no fetch/pull/push. `.openhands/` was not created or modified.

---

## 2. Isolated environment

```text
/tmp/ohb2-d05-prov-8BFSl6
```

Created with `mktemp -d` (new path; no prior `/tmp/ohb2-d05-*` directory exists on this
host). It contains only an evidence manifest; **no reconstruction was performed**, because
the Phase-2 gate (all dependencies with defensible provenance) failed.

| Artifact | Path | SHA-256 |
|---|---|---|
| Provenance manifest | `/tmp/ohb2-d05-prov-8BFSl6/provenance_manifest.json` | `c09002c7ae89c7ab04f3f237d33b661134af57470de571e21e486f9cfa35726a` |

These are isolated artifacts. They are **not** part of the project working tree.

---

## 3. Sources searched (all read-only)

| Source | Finding |
|---|---|
| Git objects — base commit `01079676351aac869d09d4d1747661cd6f07d82b` | Commit and tree `3ceb3580e3d0dfcebdd83ebbf9e285c6d4cc67bc` **exist**, but `git ls-tree 0107967 bot/review/` is **empty** — the review package was untracked at the D-05 base. |
| Git history for the review package | The **only** commit that adds `bot/review/*` is `9a34a3a` — `chore: sync complete local project state to main`, `2026-11-27 14:14:24 +0000`, a **descendant** of the base commit (`merge-base 9a34a3a 0107967 == 0107967`). Its blobs are the **post-D-06** state. |
| All 19 refs (`git for-each-ref`) | No ref contains a pre-D-05 review package. |
| Unreachable objects (`git fsck --unreachable --no-reflogs`) | **0**. No stashes. |
| Full object-database content scan | 10,090 blobs hashed with SHA-256. Only **one** of the five D-05 expected contents exists: `b44b6248…` (`tests/test_review_canary_linkage.py`, blob `b8669d44…`). |
| Conversation event stores | Only `/var/openhands/conversations/da81afef…` exists: 4,504 events (max index `04503`), and it is **this** conversation (initial message = `OHB2-NEW-CONVERSATION-BOOTSTRAP-AND-QW-P3-SCOPE-ASSESSMENT`, started 2026-11-29). The D-05 event log (`event-02634…event-07749`) is **absent**. `event-02690` in this store is an `ObservationEvent` at `2026-11-30T04:49:21` — an index collision with the D-05-era `event-02690` (`2026-11-25T03:17:18`), not the same event. |
| `/tmp` snapshots (`/tmp/ohb2-d05-recon-*`, `/tmp/ohb2-d05-deps-*`) | Absent. |
| Manifests (`reconstruction_manifest.json`, `dependency_provenance.json`) | Absent. |
| Archives (`*.tar`, `*.zip`, `*.patch`) | Only `DEF011-A-OPTION-B-REVIEW-HANDOFF.zip` (10 entries) and `BOT-FILE-BROWSER-INDEPENDENT-REVIEW-HANDOFF.zip` (11 entries). Listed with Python `zipfile` (`unzip` is not installed in this container); **no** `bot/review` path in either. |
| Copies of `collector.py` elsewhere on the host | None (only `pip/_internal/index/collector.py`). |

---

## 4. Provenance table — six required dependencies

| # | Dependency | Current SHA-256 | Recoverable? | Why not |
|---|---|---|---|---|
| 1 | `bot/review/collector.py` | `eaeb4f872086a802c9505df0f666047cccaf16a888a91d6a0eead103aa7dc895` | **NO** | Absent at base commit. Only git version is post-D-06 (`9a34a3a`); the prior dependency report records a D-06 edit `event-07745` on it, so current ≠ pre-D-05. D-05 event log absent. |
| 2 | `bot/review/evidence.py` | `6cd287b8c095d299fe5e0371bf56967aa17399dfc988b860b937d98855e8ebbe` | **NO** | Absent at base. No full-file snapshot event; only mutation events (R3/R4). Cannot prove the current file equals the last pre-D-05 state without the event log. |
| 3 | `bot/review/verdict.py` | `3f1ff3b069730e75afc8f25dfcb70e31bff69108c339a1a38df76aecd50efa95` | **NO** | Absent at base. Single historical mutation event (`event-02324`); no snapshot. |
| 4 | `bot/review/ci_contract.py` | `5f3275032dd6e621a03d8fc886664b7caae98445097d3c22a2c7c13bff54e46b` | **NO** | Absent at base. Prior report found **no write event at all** for this path. |
| 5 | `bot/db.py` | `85820281f42f111b64e3699175afc2ad10c748964d1f47d425d7dd38ac1fd911` | **NO** | HEAD version lacks `AutoReviewMembership` / `AutoReviewReservation` / `reserve_conversation_review`; the current file is a mixed state and was additionally edited after D-05 (including in the recent F-03 work, hence it no longer matches the `91b9e028…` recorded on 2026-11-27). |
| 6 | `bot/review/canary_linkage.py` | `c1797053344f51a3aed9782a512d045d461b8cca3e12a36fd228559cb053b142` | **NO** | D-01 B / D-02 provenance, not D-05. Single mutation event (`event-05872`), no creation/full-file snapshot. |

**Verified: 0 of 6. Unresolved: 6 of 6.** `bot/review/eligibility.py` is D-06-owned and out
of scope.

---

## 5. D-05 artifacts vs. available evidence

| File | Expected D-05 SHA-256 | Current SHA-256 | In git object DB? |
|---|---|---|---|
| `bot/review/github.py` | `a6274844a624ce45fd5788b648a25a4b59b16853458e06d900016badca21e1f6` | `8ec64cc2e9884a5b6aee58a25f0d27fb6107bc68a48e65424059298736884a51` | **NO** |
| `bot/review/resolver.py` | `967cbe1dd13184b30c35b28e653bb0a26e0f7a5cfb1dd1e4a93ea5e692bab6c6` | `74198472d179fce4e0859675aafa5b81403dcc0890d220f9137a632a2951ddbc` | **NO** |
| `tests/test_review_canary_linkage.py` | `b44b6248b047657bc7e82b5bb786f31348a65a2b7da675ebfa79a26a056f7b53` | `b44b6248b047657bc7e82b5bb786f31348a65a2b7da675ebfa79a26a056f7b53` | **YES** (blob `b8669d44…`) |
| `tests/test_review_d05_rename_transfer.py` | `00139e481ca33720fafb02e074be6fe917ca56bb6c5e4d5323155fdb46e2bf5d` | `fe85d72831106b558772cbcb445e7ec8669785f0851c1b6069796c2d605dfde8` | **NO** |
| `tests/test_review_resolver.py` | `30dded749e14a22a83ed56552ce6a7a646255599d269ca935bc92c239f59da73` | `b7e6fac173172edd4e04e4755de278b434ea833b5b0a59ebfb80553ccdd2f707` | **NO** |

The two hash-verified D-05 **sources** (`github.py`, `resolver.py`) exist nowhere in the
repository object database. They can only be produced by replaying the D-05 events, and
that event log is not available locally.

---

## 6. Preserved explanations (not re-derived, carried forward)

### 6.1 Heredoc newline (RESOLVED)

`event-07581` writes the D-05 test through `cat > … <<'PY'`; the terminating newline before
`PY` is part of the file. The earlier reconstruction stripped it (regex), producing
`74f9a80f…` for the body instead of `ea4b43bc…`. With the real newline, `event-07593`'s
append yields two blank lines; without it, one. This explains the `fe1801f4…` vs
`fe85d728…` delta **without** any whitespace normalisation.

### 6.2 D-05 vs D-06 (PRESERVED)

- Event-derived **D-05** content of the rename/transfer test: `00139e48…` (316 lines).
- Current working-tree file: `fe85d728…` = D-05 content **plus** D-06 `event-07749`
  (`private: False` → `private: True`).
- `ed45c74b…` was a **terminal-command** hash, not file content; it must never be used as
  a content hash.

---

## 7. Phase 2 gate — not entered

Phase 2 requires that **all** required artifacts have defensible provenance. That condition
is false (§4). No isolated clone of the base commit was created, no file was reconstructed,
no current mixed file was copied, and no content was inferred from memory. **Stop boundary
reached exactly at the missing evidence.**

---

## 8. Phase 3 — validation performed

| Check | Command | Result |
|---|---|---|
| Base commit/tree exist | `git cat-file -t 0107967…` / `3ceb358…` | `commit` / `tree` |
| Review package absent at base | `git ls-tree 0107967… bot/review/ \| wc -l` | `0` |
| Only add-commit for the package | `git log --all --diff-filter=A -- bot/review/collector.py` | `9a34a3a` only |
| No unreachable objects / stashes | `git fsck --unreachable --no-reflogs` / `git stash list` | `0` / empty |
| Full blob content scan | 10,090 blobs hashed | 1 match (`b44b6248…`) |
| Event stores present | `find / -type d -name conversations` | only `da81afef…` (this conversation) |
| Snapshot/manifest/archive search | `find` over `/tmp`, `/home`, `/` | none |

**Focused D-05 tests: NOT RUN.** The environment cannot be assembled from verified
evidence, and `pytest` is not installed in this container (`ModuleNotFoundError`), so no
test claim of any kind is made. No syntax/static check was needed for files that were not
reconstructed; nothing was compiled or executed against the D-05 tree.

---

## 9. Unresolved gaps

1. No pre-D05 full-file snapshot for `collector.py`, `evidence.py`, `verdict.py`,
   `ci_contract.py`, `canary_linkage.py`.
2. No pre-D05 `bot/db.py` containing the required `AutoReview*` schema/APIs.
3. No D-05 event log (`event-02634`…`event-07749`) on this host; the only event store
   belongs to the current conversation.
4. No reconstruction manifest from the earlier tasks; `/tmp` artifacts were not preserved.
5. `tests/test_review_resolver.py` still has no independently recorded final hash.

**What would unblock this task:** a verifiable pre-D05 snapshot set for the six
dependencies (e.g., a signed/archived export of the D-05-era event log, or a preserved
working-tree archive taken before `event-02634`), provided by an authorized source.

---

## 10. Final state

| Item | Value |
|---|---|
| Branch / HEAD / tree | `main` / `1296e153…` / `04f793b…` (unchanged) |
| Refs / backups | 19 / 3 (unchanged) |
| Staged / deleted / ignored | 0 / 0 / 8 (unchanged) |
| Modified / untracked | 19 / 5 (only this report is new) |
| Isolated artifacts | `/tmp/ohb2-d05-prov-8BFSl6/provenance_manifest.json` |

The original working tree was preserved: no application, test, config, schema, migration
or existing report was modified; the sole change is this new dated report.

---

## 11. Verdict

**`BLOCKED`.** Provenance for all six required dependencies is unrecoverable from the
sources available on this host. D-05 was **not** reconstructed and **no** focused test was
run.

- **WP-03 / D-05 remains NOT CLOSED.**
- **FIND-02 remains BLOCKED** and was not modified.
- Independent review and owner acceptance have **not** occurred.

**Next eligible action:** an authorized task that supplies verifiable pre-D05 snapshots
for the six dependencies (or an exact, complete D-05 event log), after which the isolated
reconstruction and the focused `test_review_d05_rename_transfer.py` /
`test_review_resolver.py` / `test_review_canary_linkage.py` runs can proceed.
