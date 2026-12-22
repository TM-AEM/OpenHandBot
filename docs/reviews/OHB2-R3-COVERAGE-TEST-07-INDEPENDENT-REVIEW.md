# R3 — Historical Independent Review: Coverage-Recovery Test Correction

**Artifact under review:** commit `a0b630cd363eef51ccf433f4529c82d9fd3d50bd`
**Tree:** `6a02167f6215de042993db9296bb6f2dc1344fea`
**Parent / previous baseline:** `c88890c4eb54197eb29a4992f31a10abb465fc7b`
**Repo:** `TM-AEM/OpenHandBot`
**Review type:** Strict read-only independent review (R3). No production code modified; no stage/commit/push/merge; no PR opened; no baselines/thresholds/CI changed; no production services/secrets accessed.

> **Historical scope:** This document reviews the coverage-test correction at `a0b630c` only. It is retained as historical evidence and is **not** a review or implementation report for the SOLID R1 Phase 1 attachment-store boundary (`82b44bc`). The conclusions below are unchanged from the original review.
>
> **Relocation:** Moved from the repository root to `docs/reviews/` during `OHB2-SOLID-R1-PHASE1-NONBLOCKING-FINDINGS-REMEDIATION`; only the title, scope note, and machine-specific path placeholders changed.

---

## §1 — Baseline verification (obtained DIRECTLY from GitHub, no handoff archive)

| Check | Result |
|---|---|
| `git fetch origin` | up to date |
| `git rev-parse origin/main` | `a0b630cd363eef51ccf433f4529c82d9fd3d50bd` — **exact MATCH** (main did NOT advance) |
| `git rev-parse a0b630c^{tree}` | `6a02167f6215de042993db9296bb6f2dc1344fea` — matches expected tree |
| Parent | `c88890c4…` — descends correctly from the previous baseline |
| `git show --stat a0b630c` | **only** `tests/test_coverage_ratchet_recovery.py | 51 ... 42 insertions(+), 9 deletions(-)` |

The diff is **exactly** the intended test correction (one file, the recovery test module). `origin/main` was at the expected commit — it had **not** advanced beyond `a0b630c`, so no STOP was triggered and no different revision was reviewed.

---

## §2 — Review branch / worktree (main untouched)

- Disposable git **worktree** created: `git worktree add -b review/ohb2-coverage-test-07 <review-worktree-path> a0b630cd…`
- Review worktree: `HEAD a0b630c`, branch `review/ohb2-coverage-test-07`, **clean** (no modifications; `git diff bot/db.py` empty).
- Original repo `HEAD a0b630c` on branch `arena/1fe69cba-openhandbot` — **untouched**.
- No commit, no push, no merge of the review branch. Review branch was **never pushed**.
- Mutation experiments ran **only** in a disposable `<disposable-temp-copy>` copy (now removed), never in the worktree or original repo.

---

## §3 — Environment

- git `2.39.5`; OS `Linux e2b.local 6.1.158+ x86_64`; `uid=1001(user)` (non-root); Python `3.11.2`.
- `python3.13` is **NOT installed** in this sandbox → §5/§6 on 3.13 are **UNAVAILABLE** (disclosed, not faked).

---

## §4 — The two attachment-batch tests (reviewed in isolation)

Both live in `tests/test_coverage_ratchet_recovery.py` and call `add_or_group_outbox(..., block_on_attachment_state=1, attachment_batch_id=<id>)`. Because `block_on_attachment_state=1` is truthy, the guard's **first** OR-condition (`block_on_attachment_state is None`) is bypassed, so rejection routes through the specific guard each test targets.

**Ground-truthed production guard** (in `bot/db.py::add_or_group_outbox`, verified by sha256 match between worktree and disposable copy, and by direct extraction):

```python
if (
    block_on_attachment_state is None
    or not isinstance(attachment_batch_id, str)
    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", attachment_batch_id)   # <-- format/charset guard
):
    conn.rollback(); return 0
batch_row = conn.execute(
    "SELECT * FROM attachment_batches WHERE batch_id=?", (attachment_batch_id,)
).fetchone()
if batch_row is None:                                                # <-- existence guard
    conn.rollback(); return 0
```

> NOTE / correction to earlier-session memory: an earlier read of `db.py` lines 5936–5965 (a UUID `fullmatch` pattern) was **stale/wrong**. The real guard is the `[A-Za-z0-9_-]{1,64}` charset check above; the reviewed tests behave correctly against the real code.

- **Test A — `test_add_or_group_outbox_rejects_invalid_attachment_batch_reference`**
  Creates a **real, existing** `pending` batch row with `batch_id="malformed batch id"` (plus a stored item), then asserts the malformed id is rejected: `add_or_group_outbox(...) == 0`, `count_outbox() == 0`, and `get_attachment_batch("malformed batch id").status == ATTACHMENT_BATCH_PENDING`. Comment: *"The row exists, so only the format guard can reject this identifier."* → isolates the **format/charset** guard (`"malformed batch id"` contains spaces, fails `[A-Za-z0-9_-]{1,64}`).

- **Test B — `test_add_or_group_outbox_rejects_nonexistent_attachment_batch`**
  Uses a **well-formed** `batch_id="missing_batch"` (no row), wrapped so any exception → `pytest.fail`. Asserts `result == 0` and `count_outbox() == 0`. Comment: *"This identifier passes the format guard but has no batch row."* → isolates the **existence** guard.

Both tests genuinely target **distinct** contracts: Test A's id is malformed but has a row; Test B's id is well-formed but has no row.

---

## §5 — Independent reproduction

Run on Python **3.11.2** (the only interpreter available).

| Suite | Result |
|---|---|
| Target tests (A + B) | **2 passed** |
| Full `tests/test_coverage_ratchet_recovery.py` (11 tests) | **11 passed** |
| Sibling `tests/test_db.py` + `tests/test_outbox.py` (same fixture family) | **86 passed** |

**Python 3.13:** `python3.13` not installed → **UNAVAILABLE / NOT RUN**. Not claimed as passing.

---

## §6 — Mutation analysis (on disposable copy only)

| Mutation | What was removed | Target test | Result |
|---|---|---|---|
| **A** (format guard) | only `or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", attachment_batch_id)` | Test A | **FAILS** — `assert 1 == 0` (malformed id with existing row now proceeds and writes an outbox row). Test B still **PASSES**. |
| **B** (existence guard) | only `if batch_row is None: conn.rollback(); return 0` | Test B | **FAILS** — `Failed: nonexistent batch must be rejected without an exception, got TypeError`. Test A still **PASSES**. |

Both mutations are caught by their **respective isolated** tests → the two tests genuinely encode distinct, non-overlapping contracts (the intended kill-the-right-guard behavior). The disposition is thus validated.

---

## §7 — GitHub Actions run `50981106850` (verified independently via `gh`, NOT from any supplied report)

`gh run view 50981106850 --repo TM-AEM/OpenHandBot --json ...` returned:

| Field | Value |
|---|---|
| `databaseId` | `50981106850` (the exact run requested) |
| `repository` | `TM-AEM/OpenHandBot` (via `--repo`) |
| `headSha` | `a0b630cd363eef51ccf433f4529c82d9fd3d50bd` — **exactly** the commit under review |
| `headBranch` | `main` |
| `status` | `completed` |
| `conclusion` | **`success`** |
| `workflowName` | `CI` |
| `createdAt` | `2026-12-22T05:27:29Z` |

The CI run executed on the **exact** published commit, on `main`, with conclusion **success** — independently confirmed.

---

## §8 — SOLID

The reviewed change is **test-only** (`tests/test_coverage_ratchet_recovery.py`). It introduces no production-code change, so it cannot regress the SOLID properties of the production method.

- The two target tests follow **SRP**: each isolates exactly one validation guard.
- The production method `add_or_group_outbox` is large (validation + routing + persistence in one transaction). That structure is **pre-existing and unchanged by this commit**, and is outside the narrow R3 scope (test correction only). No SOLID finding is attributable to the reviewed change.

---

## §9 — Notion

No apps connected this session → **NOT UPDATED**. No Notion page (including the txtme page) was touched.

---

## Isolation disclosure (required)

- **Artifact isolation:** ✅ The implementation was obtained **directly from `origin/main`** (`git fetch` + `rev-parse` + `git show`); no handoff archive was used or requested.
- **Workspace isolation:** ✅ Review executed in a **separate git worktree** (`review/ohb2-coverage-test-07`) plus a **disposable temporary copy** for mutations. The original repo and `main` branch were **not** modified, committed, pushed, or merged. The review branch was never pushed.
- **Host-level isolation:** ❌ **NOT independent.** This is the **same sandbox/host** as the implementation host (same `e2b.local` host, same Python 3.11.2 interpreter, and the disposable copy reused the worktree's `.venv` via symlink). Reproduction confirms the tests pass *on this host's environment*, which is the same environment that produced the commit — it is **not** a from-scratch independent machine. This is disclosed prominently and is the only isolation gap.

---

## Non-blocking observations

1. The existence-check SQL `SELECT * FROM attachment_batches WHERE batch_id=?` does **not** filter by `telegram_id` at this exact query. Ownership/isolation is enforced upstream by the routing stage (`own_batch`) and the `routing.live_batches[0].batch_id == attachment_batch_id` cross-check, and the behavior is correctly fail-closed for these tests. A separate (non-R3) review may wish to confirm owner-isolation at this specific query.
2. Earlier-session memory asserting a UUID-style format guard was **incorrect**; the real guard is the `[A-Za-z0-9_-]{1,64}` charset check. The reviewed tests are correct against the real code.

---

## §11 — Verdict

### ✅ PASS (with the caveats below)

All three PASS gates are satisfied:

1. **Exact revision (§1):** `origin/main == a0b630c`, tree `6a02167…` matches, descends from `c88890c4`, and the diff is exactly the intended one-file test correction. Main had not advanced → no STOP.
2. **Independent test reproduction (§5):** Both target tests + the full recovery file + relevant DB/outbox tests reproduce **passing on Python 3.11**. Python 3.13 is **UNAVAILABLE** (not installed) and is explicitly **not** claimed.
3. **Both mutations caught (§6):** Removing the format guard fails Test A only; removing the existence guard fails Test B only — proving genuine isolation of the two contracts.

**Caveats:** (a) Host-level isolation is **not** independent (same sandbox/host/interpreter as the implementation — disclosed above). (b) 3.13 results are UNAVAILABLE, not failed. (c) Owner acceptance/closure is **NOT granted** per standing instruction — this is an independent review verdict only.

**Owner acceptance / closure:** ❌ NOT GRANTED.
