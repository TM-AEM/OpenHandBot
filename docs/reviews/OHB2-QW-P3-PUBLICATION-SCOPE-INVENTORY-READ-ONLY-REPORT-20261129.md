# OHB2-QW-P3 — Publication Scope Inventory (Read-Only) Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-PUBLICATION-SCOPE-INVENTORY-READ-ONLY`
**Type:** read-only inventory and proposal. No Git mutation, no publication, no CI.
**Verdict:** **READY_WITH_NOTES_FOR_OWNER_PUBLICATION_DECISION**

> This verdict is **advisory only**. It is **not** authorization to stage, commit, push, open a
> PR, merge, deploy, release, or run CI. Nothing was staged, committed, or pushed.

---

## 1. Preflight facts (observed in this workspace)

| Item | Value |
|---|---|
| Repository root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream | **none** (`fatal: no upstream configured for branch …`) |
| Remotes (local config) | `origin  https://github.com/TM-AEM/OpenHandBot.git (fetch)` / `(push)` — single remote |
| Local remote refs | `origin/main`, `origin/agent/*`, `origin/openhands-workspace-3fzjrag7N42ODiBGFSikHb`, `origin/review/*`, `origin/release/*` — **this branch is not among them** |
| Staged | none |
| Deletions | none |
| Renames | none |
| Modified (tracked) | 14 |
| Untracked | 12 |
| Diff summary | `14 files changed, 296 insertions(+), 33 deletions(-)` |
| `git diff --check` | clean (exit 0) |
| Working tree | **DIRTY** (all QW work is uncommitted) |

Ignored, relevant artifacts (must never be committed):

```
!! .coverage
!! .pytest_cache/
!! __pycache__/  tests/__pycache__/  bot/__pycache__/  bot/web/__pycache__/
!! bot/review/__pycache__/  automation/autopush/__pycache__/
```

`.agent/PROGRESS.md` exists but is **tracked and unmodified** (`git ls-files` matches; `git diff`
empty; present in `HEAD`) → outside the publication scope and must not be touched.
`.openhands/` does not exist in this repository.

---

## 2. Reconciliation against the prior reported baseline

| Check | Prior report | Now | Match |
|---|---|---|---|
| HEAD / tree | `dbe95e1…` / `4260d54…` | same | ✅ |
| Modified tracked | 14 | 14 | ✅ |
| Untracked | 11 | 12 (+ the CI-readiness audit report) | ✅ explained |
| Staged / deleted | 0 / 0 | 0 / 0 | ✅ |
| Diff summary | 296+/33− | 296+/33− | ✅ |

Recorded SHA-256 values from the WP reports still hold for every re-checked file
(ci.yml `13b33d21…`, verify.yml `837568db…`, requirements-dev `649739f0…`, .gitignore `b669a783…`,
baseline `615072b4…`, ratchet test `c0764805…`, REGRESSION_GATE `a84f66d8…`, README `d5d5b5d7…`,
RUNBOOK `8676a2ad…`, `test_verify_workflow_security.py` `e4807a07…`, WP-2 tests `4c38bbc4…` /
`85a6167f…`). **No drift** since those reports were written.

---

## 3. Inventory and attribution

### 3.1 Modified tracked files (14)

| # | Path | Class | Evidence |
|---|---|---|---|
| 1 | `.github/workflows/ci.yml` | (a) | Diff is only: pytest step gains `--cov=bot --cov=main --cov-report=json:coverage.json` + new "Coverage ratchet" step (WP-01 §5). No other hunk. |
| 2 | `.github/workflows/verify.yml` | (a) | Diff is only: `- "openhands-workspace-*"` push trigger (WP-04) + the same coverage command/gate (WP-01). |
| 3 | `.gitignore` | (a) | `+.coverage` `+coverage.json` (WP-01 §5.3); `coverage/` already existed. |
| 4 | `README.md` | (a) | Replaces the stale single-CI paragraph with `ci.yml` vs `verify.yml` + timeout/warnings policy (WP-05 §4.2, +10/−3 = current 13). |
| 5 | `docs/OPERATIONS_RUNBOOK.md` | (a) with note | WP-05 §4.3 (+52/−23 = current 75): §6 CI/timeout policy **plus** §4 maintenance/shutdown and §7 retention corrections. See §4. |
| 6 | `docs/REGRESSION_GATE.md` | (a) | WP-05 §4.1 (two workflows + timeout policy) then WP-01 §5.7 (coverage gate section, acceptance criterion 2). Cumulative +39/−3 = current 42. |
| 7 | `pytest.ini` | (a) | `markers =` + `smoke:` line (WP-03 §5.1). |
| 8 | `requirements-dev.txt` | (a) | `pytest-cov==7.1.0` + Arabic comment (WP-01 §5.1). |
| 9 | `tests/test_app.py` | (a) | `+@pytest.mark.smoke` (WP-03 §5.2). |
| 10 | `tests/test_bootstrap.py` | (a) | Two `+@pytest.mark.smoke` (WP-03 §5.2). |
| 11 | `tests/test_config.py` | (a) | `+@pytest.mark.smoke` (WP-03 §5.2). |
| 12 | `tests/test_db_maintenance.py` | (a) | `+import pytest`, `+@pytest.mark.smoke` (WP-03 §5.2). |
| 13 | `tests/test_outbox.py` | (a) | `+@pytest.mark.smoke` (WP-03 §5.2). |
| 14 | `tests/test_verify_workflow_security.py` | (a) | +34 lines: workspace-pattern assertions, CI-leak guard, 2 negative controls (WP-04 §changes). |

### 3.2 Untracked files (12)

| # | Path | Class | Evidence |
|---|---|---|---|
| 15 | `docs/quality/COVERAGE-BASELINE.md` | (a) | Created by WP-01; provenance block names this commit/tree; machine markers `3.13=14237/15980`, `3.11=14226/15980`. |
| 16 | `tests/test_coverage_ratchet.py` | (a) | WP-01 §5.5 (26 tests: snippet parity, wiring, control behaviours). |
| 17 | `tests/test_smoke_marker.py` | (a) | WP-03 §5.3 (3 guard tests: registration, exact 6-node set, live-suite exclusion). |
| 18 | `tests/test_db_thread_affinity.py` | (a) | WP-02 (static AST guard; docstring states scope; 17 tests reported). |
| 19 | `tests/test_reaper_thread_affinity.py` | (a) | WP-02 (behavioural thread proof; 4 tests reported). |
| 20 | `docs/reviews/OHB2-QW-P2-WP03-SMOKE-MARKER-…-REPORT-20261129.md` | (b) | WP-03 evidence record. |
| 21 | `docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-…-REPORT-20261129.md` | (b) | Scope assessment evidence. |
| 22 | `docs/reviews/OHB2-QW-P3-WP01-COVERAGE-BASELINE-RATCHET-…-REPORT-20261129.md` | (b) | WP-01 evidence; the hash source used above. |
| 23 | `docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-…-REPORT-20261129.md` | (b) | WP-02 evidence. |
| 24 | `docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-…-REPORT-20261129.md` | (b) | WP-04 evidence. |
| 25 | `docs/reviews/OHB2-QW-P3-WP05-QUALITY-DOCUMENTATION-…-REPORT-20261129.md` | (b) | WP-05 evidence; also the attribution source for RUNBOOK. |
| 26 | `docs/reviews/OHB2-QW-P3-CI-READINESS-READ-ONLY-AUDIT-…-REPORT-20261129.md` | (b) | Prior CI-readiness audit (untracked evidence). |

Class counts: **(a) 19**, **(b) 7**, **(c) 0**, **(d) 0**. No path was classified by filename alone;
each was confirmed by diff hunk or by the owning report's change list.

This inventory report itself is the 27th new file (created by this task, §9).

---

## 4. Mixed-content analysis

### 4.1 `docs/OPERATIONS_RUNBOOK.md` — single task, two subjects (include, with note)

The 75-line diff mixes two subjects:

- **Quality-workflow content** (§6): `ci.yml` vs `verify.yml` bullets and the no-per-test-timeout /
  warnings policy.
- **Production-behaviour corrections** (§4 maintenance, §4 shutdown, §7 retention/pruning, risk
  bullets, source refs).

Attribution is nevertheless **single-task and documented**: WP-05 §4.3 enumerates every one of
these hunks ("§4 maintenance… §4 shutdown… §7 retention… §7 guarantee/risk… §7 source refs"), and
§3 maps each fact to source. The corrections describe behaviour that is **already committed**:

```
git show HEAD:bot/db.py     | grep -c acknowledgment_boundary   → 6
git show HEAD:bot/app.py    | grep -c cancel_cleanup_tasks      → 2
git show HEAD:bot/polling.py| grep -c "boundary + 1"            → 2
git status (bot/ , main.py)                                     → none modified
```

So including the file publishes **documentation alignment to HEAD**, not uncommitted production
behaviour. No category (c)/(d) content was found in it.

**Owner decision:** include wholesale (recommended — excluding it would leave the runbook
asserting the pre-Stage-3 "blind prune" behaviour, which is now false), or request a hunk-level
split so only the §6 quality-workflow hunk ships. A split requires partial staging
(`git add -p`), which this read-only task did not perform.

### 4.2 Files touched by two QW work-packages (no separation needed)

- `docs/REGRESSION_GATE.md` — WP-05 (workflows/timeout) then WP-01 (coverage gate).
- `.github/workflows/verify.yml` — WP-01 (gate) and WP-04 (workspace trigger).

Both contributors are QW work, so no unrelated content is involved. Consequence for the plan:
each of these files should be committed **whole in a single commit** (no hunk splitting proposed).

### 4.3 No true QW/unrelated mixtures

No modified or untracked path contains user-owned or unrelated edits. There is nothing to
"preserve but exclude" beyond the denylist in §6.

---

## 5. Missing artifacts and inconsistencies

| Item | Status | Evidence |
|---|---|---|
| QW-P0 contract docs, QW-P1 timeout policy, QW-P2 WP-1/2/4/5 reports | **Absent from this tree** | `docs/reviews` holds only QW-P2-WP03 + QW-P3 set; scope assessment §2 records the same. Their content is UNVERIFIED here. |
| `docs/quality/WORKFLOW.md`, `RISK-MAP.md`, `TEST-RUNTIME-POLICY.md` | **Absent, intentionally** | WP-05 §2 documents that creating them would invent policy; `docs/quality/` holds only `COVERAGE-BASELINE.md`. |
| Coverage gate pieces (workflow steps, baseline, ratchet test, docs) | **All present** | ci.yml/verify.yml gate steps, `docs/quality/COVERAGE-BASELINE.md`, `tests/test_coverage_ratchet.py`, REGRESSION_GATE §gate. |
| Smoke marker pieces (config, decorators, guard) | **All present** | `pytest.ini:5–6`, 6 decorators (AST), `tests/test_smoke_marker.py`. |
| Thread-affinity pieces | **All present** | Both WP-2 test files; no production change needed. |
| Historical statement in WP-05 report: "No coverage gate (pytest-cov absent)" | **Now stale, in the report only** | WP-01 added `pytest-cov==7.1.0` and the gate afterwards and updated `REGRESSION_GATE.md`. No live doc repeats the stale claim (grep of README/RUNBOOK/REGRESSION_GATE for coverage → only the new gate section). |
| Doc path references | **No dangling repo paths** | Extraction of backticked `*.md/*.py/*.yml/*.txt/*.ini` refs from the four changed docs found only bare filenames (`ci.yml`, `verify.yml`), the package name `coverage.py`, and the generated `coverage.json` — not broken links. |

---

## 6. Proposed publication plan (proposal only)

### 6.1 Allowlist — 26 paths (all QW-attributable)

```
# (a) implementation
.github/workflows/ci.yml
.github/workflows/verify.yml
.gitignore
README.md
docs/OPERATIONS_RUNBOOK.md            # see §4.1 owner decision
docs/REGRESSION_GATE.md
pytest.ini
requirements-dev.txt
tests/test_app.py
tests/test_bootstrap.py
tests/test_config.py
tests/test_db_maintenance.py
tests/test_outbox.py
tests/test_verify_workflow_security.py
docs/quality/COVERAGE-BASELINE.md
tests/test_coverage_ratchet.py
tests/test_smoke_marker.py
tests/test_db_thread_affinity.py
tests/test_reaper_thread_affinity.py

# (b) evidence records
docs/reviews/OHB2-QW-P2-WP03-SMOKE-MARKER-IMPLEMENTATION-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-WP01-COVERAGE-BASELINE-RATCHET-IMPLEMENTATION-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-IMPLEMENTATION-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-WP05-QUALITY-DOCUMENTATION-IMPLEMENTATION-REPORT-20261129.md
docs/reviews/OHB2-QW-P3-CI-READINESS-READ-ONLY-AUDIT-REPORT-20261129.md
```

Hashes for the implementation set are listed in §7.

### 6.2 Denylist — must remain untouched / uncommitted

| Path | Reason |
|---|---|
| `.agent/PROGRESS.md` | tracked, unmodified, present in HEAD; not QW work |
| `.coverage` | ignored measurement artifact |
| `coverage.json` (if generated) | ignored artifact (`gitignore` L6) |
| `.pytest_cache/` | ignored |
| `__pycache__/` (all dirs) | ignored bytecode |
| `node_modules/`, `dist/`, `build/` | ignored build/dependency trees |
| `.env*` | ignored secrets file pattern |
| any path outside the 26-path allowlist | not in scope |

### 6.3 Recommended minimal commit grouping (3 commits)

| Order | Message (suggested) | Paths |
|---|---|---|
| 1 | `test: add QW smoke marker and thread-affinity guards` | `pytest.ini`, `tests/test_app.py`, `tests/test_bootstrap.py`, `tests/test_config.py`, `tests/test_db_maintenance.py`, `tests/test_outbox.py`, `tests/test_smoke_marker.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py` |
| 2 | `ci: add fail-closed line-coverage ratchet for 3.11/3.13` | `.github/workflows/ci.yml`, `.github/workflows/verify.yml`, `requirements-dev.txt`, `.gitignore`, `docs/quality/COVERAGE-BASELINE.md`, `tests/test_coverage_ratchet.py`, `tests/test_verify_workflow_security.py` |
| 3 | `docs: align quality docs with current workflows and gate` | `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/REGRESSION_GATE.md`, the 7 `docs/reviews/OHB2-QW-*.md` reports |

Rationale:

- Commit 2 keeps the gate, its baseline document and its tests **atomic** — the gate fails closed
  (exit 2) if `docs/quality/COVERAGE-BASELINE.md` is absent, so they must land together.
- `verify.yml` carries both WP-01 and WP-04 hunks; committing it whole avoids hunk staging.
- `tests/test_verify_workflow_security.py` travels with `verify.yml` so the guard and the trigger
  change stay in one commit (the WP-04 red→green evidence depends on that pairing).
- Commit 1 is behaviour-neutral for CI (tests only) and can precede safely.

**Push ordering caveat:** `verify.yml` fires on **every** push to this branch. If the owner pushes
commit 1 alone, CI runs the **old** workflow (no gate) and proves little. Recommended: commit all
three, then push **once**, so the run exercises the new workflow.

### 6.4 Branch / remote assumptions (no invention)

- Push target: existing remote `origin` → `https://github.com/TM-AEM/OpenHandBot.git`.
- Branch: `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` (current). No upstream is configured; the
  branch does **not** appear in the locally cached remote refs. Whether it exists on the remote is
  **UNVERIFIED** (no fetch allowed). If it does not, the first `git push -u origin <branch>` would
  create it — a decision for the owner.
- Alternative: an `agent/**` branch would also satisfy `verify.yml`. Not recommended here because
  it would abandon the current workspace branch and is a bigger deviation.
- **No remote branch, upstream, or PR is invented or proposed as already existing.**

### 6.5 What CI would run on that push (from local workflow definitions only)

`openhands-workspace-*` matches **`verify.yml` only**; `ci.yml` is main-only and will not run.

`verify.yml` on push:

1. `validate` (5 min): takes `github.sha`, enforces `^[0-9a-f]{40}$`.
2. `python` matrix 3.11 / 3.13 (15 min): checkout the requested SHA with `fetch-depth: 0`, assert
   the checked-out SHA equals it, `setup-python@v5` + pip cache, `pip install -r
   requirements-dev.txt`, `pyflakes bot/ automation/ tools/ main.py tests/`, `pip-audit -r
   requirements-dev.txt`, `bandit … -lll -s B613`, `pytest -q --cov=bot --cov=main --cov-report=…
   json:coverage.json`, then the inline integer ratchet.
3. `frontend` (15 min): Node 24, `npm ci`, `node --test tests/frontend/*.test.js`, `npm run build`,
   `npm run lint`.

No artifacts are uploaded; permissions are `contents: read`.

### 6.6 Pre-publication prerequisites

1. **Owner authorization** for stage/commit/push (this report grants none).
2. **Python 3.13 patch drift — must be handled, never by lowering the baseline.** Baseline was
   measured on **3.13.15**; CI resolves the latest 3.13 patch (local uv index lists **3.13.18**).
   If the first run reports different totals, re-measure with the documented command and **raise**
   the `python=3.13` marker; `docs/quality/COVERAGE-BASELINE.md:58–59` forbids lowering.
   (3.11 baseline 3.11.18 matches the latest 3.11 patch in the local index.)
3. **Run the full suite once locally before pushing.** Not possible in this container
   (`pytest` absent, Python 3.11 absent, no package cache; installing needs a registry). Recorded
   prior results (WP-01: 4476 passed; WP-03: 4479 passed) are prior-reported, not re-verified here.
4. **Verify nothing ignored is staged** (`.coverage`, `coverage.json`, `__pycache__/`,
   `.pytest_cache/`).
5. Decide the `docs/OPERATIONS_RUNBOOK.md` scope question (§4.1).

---

## 7. Verification performed (bounded, read-only, no artifacts)

| Check | Command / method | Result |
|---|---|---|
| Root/branch/HEAD/tree | `git rev-parse …` | as §1 |
| Upstream | `git rev-parse --abbrev-ref --symbolic-full-name @{u}` | none configured |
| Remotes | `git remote -v` | `origin` → `TM-AEM/OpenHandBot.git` only |
| Status | `git status --porcelain=v1 -uall` | 14 M, 12 ??, 0 staged, 0 deleted |
| Diff | `git --no-pager diff --stat` | 14 files, 296+/33− |
| Whitespace | `git diff --check` | exit 0 |
| Workflow diffs | `git diff -- .github/workflows/{ci,verify}.yml` | only gate + workspace trigger hunks |
| RUNBOOK attribution | read WP-05 §4.3 + diff | every hunk listed by WP-05 |
| Committed-code alignment | `git show HEAD:bot/{db,app,polling}.py \| grep -c …` | 6 / 2 / 2 → corrections match HEAD |
| Production drift | `git status` filter `bot/` `main.py` | none |
| Smoke membership | stdlib AST walk | exactly 6, matches guard `EXPECTED` |
| Baseline integrity | stdlib reconcile of table vs markers | identical |
| Gate snippet identity | extract from both workflows | identical |
| Doc path refs | stdlib extraction + `Path.exists()` | no dangling repo paths (§5) |
| `.agent` state | `git ls-files` / `git diff` | tracked, unmodified |

Hashes (implementation set):

```
13b33d21…df259c28  .github/workflows/ci.yml
837568db…9883b03   .github/workflows/verify.yml
b669a783…5544916c4 .gitignore
d5d5b5d7…593ce37   README.md
8676a2ad…ceb42dd   docs/OPERATIONS_RUNBOOK.md
a84f66d8…44ad7c97  docs/REGRESSION_GATE.md
36f90d99…e3f04d3   pytest.ini
649739f0…dad8413b  requirements-dev.txt
377cf61b…b87232b   tests/test_app.py
3873c406…8f67b     tests/test_bootstrap.py
aa31f63d…f30a90f   tests/test_config.py
36ebc986…4106ec    tests/test_db_maintenance.py
1a05223d…e0f54     tests/test_outbox.py
e4807a07…f5d567    tests/test_verify_workflow_security.py
615072b4…9f2b9d6   docs/quality/COVERAGE-BASELINE.md
c0764805…2e2fb6    tests/test_coverage_ratchet.py
9f63fdcd…fab25b2   tests/test_smoke_marker.py
4c38bbc4…4efb1d    tests/test_db_thread_affinity.py
85a6167f…ec4c8b    tests/test_reaper_thread_affinity.py
```

---

## 8. Limitations / UNVERIFIED

- **No test execution**: `pytest` is absent, Python 3.11 is not installed, and the package cache is
  empty; installing would require a registry, which this task forbids. All test outcomes cited are
  **prior-reported**, not re-run.
- **No YAML parser** (PyYAML absent) — workflow facts come from structural text analysis.
- **No fetch**: whether the branch exists on `origin` is UNVERIFIED; the local remote-ref cache is
  the only evidence and it does not list it.
- **No hunk-level separation** was performed or attempted (read-only); the RUNBOOK split option in
  §4.1 is described, not executed.
- QW-P2 WP-1/2/4/5 reports and QW-P0/P1 artifacts are absent from this tree; their content cannot
  be verified here.
- The WP-05 report contains two statements that were true when written but are now historical
  ("no coverage gate", "pytest-cov absent"); they are not repeated in any live document.

---

## 9. Report creation status

`docs/reviews/OHB2-QW-P3-PUBLICATION-SCOPE-INVENTORY-READ-ONLY-REPORT-20261129.md` did not exist
before this task (`ls` → `No such file or directory`); it was created without overwriting anything.
This report is the **only** file written by this task. No other file was edited, renamed, deleted,
or reformatted; `.agent/` and all ignored artifacts were left untouched.

---

## 10. Verdict

**READY_WITH_NOTES_FOR_OWNER_PUBLICATION_DECISION**

All 26 working-tree paths are attributable to QW work (19 implementation, 7 evidence reports);
no unrelated or uncertain content was found; the gate, baseline, smoke marker, thread-affinity
tests, docs and reports are all present and mutually consistent; and the only workflow that would
run on a push of this branch is `verify.yml`. The notes are: (1) the 3.13 patch-version drift that
must be re-measured upward, never downward; (2) `OPERATIONS_RUNBOOK.md` carries documented
production-behaviour corrections alongside quality-workflow text; (3) remote branch existence is
unverified; (4) no fresh test run was possible in this container.

**Advisory only — not authorization to stage, commit, push, open a PR, merge, deploy, release, or
run CI.**
