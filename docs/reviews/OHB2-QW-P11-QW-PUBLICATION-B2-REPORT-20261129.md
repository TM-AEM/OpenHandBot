# OHB2-QW-P11 — QW Publication B2 Report (2026-11-29)

**Task ID:** `OHB2-QW-P11-QW-PUBLICATION-B2`
**Scope:** publish the audited accumulated QW work; RUNBOOK limited to hunks H1/H2/H3 (B2).
**Verdict:** **DONE** — 6 local commits, published to `origin/openhands-workspace-3q9EHQwMRqJjE9dsuXFqus`, CI run green.

> This report was written as a local artifact during QW-P11 and was not committed or pushed then
> (it records its own publication). It is published in the QW-P13 (B3) follow-up commit, which is
> why it cannot contain its own commit SHA.

---

## 1. Preflight (before any change)

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` (no upstream) |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Origin | `https://github.com/TM-AEM/OpenHandBot.git` |
| `origin/main` | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` (identical to local HEAD) |
| Remote same-name branch | **absent** (`git ls-remote --heads`) |
| Status | **19 modified / 21 untracked / 0 staged / 0 deleted / 0 renamed** |
| Diffstat | `19 files changed, 360 insertions(+), 39 deletions(-)` |
| `git diff --check` | exit 0 |
| RUNBOOK sha256 | `8676a2adc74c01ac6a6f9b4b3d1e76d24a763c729bd79d86e6201bdb2ceb42dd` (matches the QW-P3 inventory) |
| Environment | `/tmp/qw-p6/venv` — Python 3.13.15, pytest 9.0.3 |

Matches the QW-P10 final state exactly → no unexplained drift.

---

## 2. Path-by-path inventory (rebuilt from actual diffs)

### 2.1 Modified (19) — every hunk inspected

| Path | Content verified | Commit |
|---|---|---|
| `.github/workflows/ci.yml` | coverage command + ratchet step only | C3 |
| `.github/workflows/verify.yml` | `openhands-workspace-*` trigger + coverage command/ratchet | C3 |
| `.gitignore` | `+.coverage`, `+coverage.json` | C3 |
| `requirements-dev.txt` | `pytest-cov==7.1.0` + comment | C3 |
| `pytest.ini` | `markers =` / `smoke:` only | C1 |
| `tests/test_app.py`, `test_bootstrap.py`, `test_config.py`, `test_db_maintenance.py`, `test_outbox.py` | `@pytest.mark.smoke` only | C1 |
| `tests/test_verify_workflow_security.py` | workspace-pattern assertions + negative controls | C3 |
| `README.md` | two-workflow + timeout/warnings paragraph | C4 |
| `docs/REGRESSION_GATE.md` | workflows, timeout policy, coverage-gate section | C4 |
| `docs/OPERATIONS_RUNBOOK.md` | **H1/H2/H3 only** (§6 quality-workflow) | C4 |
| `tests/conftest.py` | fixture-owned `pytest.MonkeyPatch()` | C5 |
| `tests/test_attachment_staging_a1.py`, `test_def011_fs_offload.py`, `test_repair_plan_02_life01_opportunistic_cleanup.py`, `test_repair_plan_02_life02_crash_recovery.py` | `Path.read_text` at the five P9 sites | C5 |

### 2.2 Untracked (21) — all QW-attributable

6 implementation/docs: `docs/quality/COVERAGE-BASELINE.md`, `tests/test_coverage_ratchet.py`,
`tests/test_smoke_marker.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py`,
`tests/test_test_database_cleanup.py`.

15 evidence reports: `docs/reviews/OHB2-QW-P{2,3,4,5,6,7,8,9,10}-*.md` (P3 set = 7 files).

**Exclusions:** none. No path was uncertain or unrelated; no generated artifact (`.coverage`,
`coverage.json`, caches) was staged.

---

## 3. RUNBOOK B2 hunk isolation (H1/H2/H3)

No repository document defines H1–H8; the mapping was derived from the diff and recorded here:

- The RUNBOOK diff contains **6 hunks**. One hunk (`@@ -268,8 +274,15 @@`, §6 CI/timeout) contains
  **exactly three added bullets** → **H1** (`ci.yml`), **H2** (`verify.yml`), **H3**
  (no per-test timeout / warnings policy).
- The remaining **five hunks** (`-U3`) are **H4–H8**, left unpublished. They carry **six** logical
  corrections: H4 = §4 maintenance + §4 shutdown (one hunk), H5 = §7 retention, H6 = §7 guarantee,
  H7 = §7 risk, H8 = §7 source references. At `-U0` the same content splits into 7 change groups.

This matches the QW-P3 inventory §4.1 recommendation ("only the §6 quality-workflow hunk ships").

### Proof of isolation

```
worktree sha before = 8676a2adc74c01ac6a6f9b4b3d1e76d24a763c729bd79d86e6201bdb2ceb42dd
worktree sha after  = 8676a2adc74c01ac6a6f9b4b3d1e76d24a763c729bd79d86e6201bdb2ceb42dd
hunks: full=6  staged=1  unstaged=5
staged hunk header: @@ -268,8 +268,15 @@
PASS: exactly the §6 quality-workflow hunk staged; other 5 hunks untouched in worktree
```

Note: the proof block prints the header produced by applying the single hunk to HEAD (`+268`),
which differs from the source diff header (`+274`) by the −6 line offset `git apply` computed;
the applied content is identical.

Content multiset check: `content(staged) + content(unstaged) == content(full)` → nothing added, lost or
altered. After the commit, the working tree still holds **only** H4–H8:

```
$ git status --porcelain -- docs/OPERATIONS_RUNBOOK.md
 M docs/OPERATIONS_RUNBOOK.md
$ git diff --numstat -- docs/OPERATIONS_RUNBOOK.md
43      21      docs/OPERATIONS_RUNBOOK.md
```

and the published portion is one hunk, `+9/−2`.

---

## 4. Validation before commit

| Check | Result |
|---|---|
| `git diff --check` (worktree) | exit 0 |
| `git diff --cached --check` (each commit) | clean |
| Full suite, `--cov` + `-W always::ResourceWarning` | **4483 passed**, 77 warnings, 0 db / 0 file ResourceWarning, 381.70 s |
| Coverage (3.13) | **14237/15980 = 89.0926 %** — exactly the baseline |
| Smoke (`-m smoke`, QW-P10) | 6 passed |
| Focused QW set (QW-P10) | 109 passed |

---

## 5. Commits (local)

| # | SHA | Subject | Paths |
|---|---|---|---|
| C1 | `252e5b24cb01bc0662b6a97a12a13cbcb4d59280` | `test(qw): add smoke markers for core wiring checks` | 7 (pytest.ini + 5 tests + `test_smoke_marker.py`) |
| C2 | `eeca67aca049de55bdf26e5f3e100fdd5aff262f` | `test(qw): add database and reaper thread-affinity guards` | 2 |
| C3 | `56cf3437de2a03e8f6012dc98baa1d01c92179b` | `ci(qw): add coverage ratchet gate and workspace branch trigger` | 7 |
| C4 | `1985dbd17e6f2eb5262cf8c573b658fadd2c98ea` | `docs(qw): document CI workflows, timeout policy and coverage gate` | 3 (README, REGRESSION_GATE, RUNBOOK H1/H2/H3) |
| C5 | `5877f7ea3719825cda67be9849c342e64be2839b` | `test(qw): close test sqlite connections and file handles deterministically` | 6 |
| C6 | `3f76b9b69b8928b7d617b3a56cd020b5c41df392` | `docs(qw): add QW-P2..P10 evidence reports` | 15 |

Published range: `dbe95e1a..3f76b9b` — **40 files changed, 5067 insertions(+), 18 deletions(-)**.
No `bot/` or `main.py` path appears in the range.

---

## 6. Push

```
$ git push -u origin HEAD:refs/heads/openhands-workspace-3q9EHQwMRqJjE9dsuXFqus
 * [new branch]      HEAD -> openhands-workspace-3q9EHQwMRqJjE9dsuXFqus
branch '…' set up to track 'origin/…'.
exit 0
```

- Remote ref did not exist → new branch, **no force**, no history rewrite.
- Post-push: `git ls-remote` = `3f76b9b69b8928b7d617b3a56cd020b5c41df392` = local `HEAD`.
- `main` untouched (`origin/main` still `dbe95e1a…`).

---

## 7. Automatically triggered workflows

| Workflow | Trigger | Fired? |
|---|---|---|
| `.github/workflows/ci.yml` | `push`/`pull_request` on **`main`** | **No** (branch is not `main`) |
| `.github/workflows/verify.yml` | `push` on `agent/**` and **`openhands-workspace-*`** | **Yes** |

Run: **https://github.com/TM-AEM/OpenHandBot/actions/runs/46305866208** (`Verify agent branch`, event `push`, head `3f76b9b`).

| Job | Conclusion |
|---|---|
| Validate requested SHA | **success** |
| Python 3.13 checks | **success** |
| Python 3.11 checks | **success** |
| Frontend tests (Node) | **success** |

CI evidence:

```
coverage-ratchet: python=3.13 baseline=14237/15980 current=14237/15980 → PASS (non-decreasing)
coverage-ratchet: python=3.11 baseline=14226/15980 current=14226/15980 → PASS (non-decreasing)
4483 passed, 77 warnings   (3.13 job)
4483 passed, 77 warnings   (3.11 job)
```

Status and job conclusions were read live with `gh run view` (20:19–20:24 UTC) — they are live
observations, not results derived from the local test run. The raw log captured at the time
(`/tmp/qw-p11/ci.log`) lived on ephemeral storage and is no longer present, so these results
cannot be re-verified offline.

This also closes the standing **"Python 3.11 NOT VALIDATED"** caveat: 3.11 coverage equals the
baseline exactly and the full suite passes there.

---

## 8. Final state

| Item | Value |
|---|---|
| Local HEAD / remote ref | `3f76b9b69b8928b7d617b3a56cd020b5c41df392` (identical) |
| Upstream | `origin/openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Working tree | `M docs/OPERATIONS_RUNBOOK.md` only (**H4–H8**, +43/−21, intentionally unpublished) |
| Staged / deleted | 0 / 0 |
| Untracked | this report only |
| `origin/main` | `dbe95e1a…` — unchanged |

---

## 9. Local vs remote vs CI

- **Local commits:** C1–C6 exist in the local branch.
- **Remote publication:** all six are on `origin/openhands-workspace-3q9EHQwMRqJjE9dsuXFqus`; `main` untouched.
- **CI:** one run, green on all jobs (3.11, 3.13, frontend, SHA validation).
- **Deliberately not published at P11:** RUNBOOK H4–H8 (owner B2 scope) and this report
  (both published later under B3 / QW-P13).

---

## 10. Blockers

None. No phase was blocked; no force/reset/clean/stash/checkout/rebase/PR/merge/release/deploy was used,
and no manual CI dispatch was performed.
