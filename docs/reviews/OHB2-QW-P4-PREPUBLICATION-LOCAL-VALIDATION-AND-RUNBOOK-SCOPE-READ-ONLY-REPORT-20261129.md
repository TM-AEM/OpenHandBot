# OHB2-QW-P4 — Pre-Publication Local Validation and RUNBOOK Scope (Read-Only) Report

**Task ID:** `OHB2-QW-P4-PREPUBLICATION-LOCAL-VALIDATION-AND-RUNBOOK-SCOPE-READ-ONLY`
**Date:** 2026-11-29
**Type:** strictly local / read-only assessment. One file written (this report).
**Verdict:** **BLOCKED**

> Advisory only. This verdict grants **no** authority to stage, commit, push, open a PR, merge,
> deploy, release, or run CI. Nothing was staged, committed, pushed, or dispatched.

**Why BLOCKED (short):** the code/consistency evidence is green, but the task's own rule —
"do not claim readiness if local validation remains unverified" — applies: no `pytest`, no
`pytest-cov`/`coverage`, and no Python 3.11 exist in this container, and installing them is
forbidden. Focused tests, smoke collection, full suite and coverage re-measurement are therefore
**NOT RUN**. No defect was found; the block is environmental.

---

## 1. Preflight

| Item | Value |
|---|---|
| Repository root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream | **none** (`fatal: no upstream configured for branch …`) |
| Remotes | `origin https://github.com/TM-AEM/OpenHandBot.git (fetch)` / `(push)` — only remote |
| Staged | none |
| Deleted | none |
| Renamed | none |
| Modified (tracked) | 14 |
| Untracked | 13 |
| Diff | `14 files changed, 296 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 (clean) |
| Uncommitted `bot/` or `main.py` | none |

Ignored artifacts present (must never be committed): `.coverage`, `.pytest_cache/`,
`__pycache__/`, `tests/__pycache__/`, `bot/__pycache__/`, `bot/web/__pycache__/`,
`bot/review/__pycache__/`, `automation/autopush/__pycache__/`.
`.agent/PROGRESS.md` is tracked and unmodified (present in `HEAD`) → outside scope.
`.openhands/` does not exist.

**Reconciliation with prior baselines:** identical to the publication-scope inventory
(14 modified, 12 untracked then; 13 now because that inventory report itself is untracked).
Diffstat and HEAD/tree unchanged. Key hashes unchanged (`ci.yml 13b33d21…`,
`verify.yml 837568db…`, baseline `615072b4…`, ratchet test `c0764805…`, smoke test `9f63fdcd…`).

---

## 2. Installed toolchain (observed)

| Tool | Availability | Version |
|---|---|---|
| `python` / `python3` / `python3.13` | present | **3.13.15** (`/usr/local/bin/python`) |
| `python3.11`, `python3.12` | **absent** | — |
| `pytest` | **absent** (`No module named pytest`; `pip list` = `pip 26.2.2` only) | — |
| `pytest-cov`, `coverage` | **absent** | — |
| user site-packages | empty | — |
| `uv` | present, cache 36 KB (interpreters only) | index lists 3.13.18 and 3.11.18 as `<download available>` |
| `node` / `npm` | present | **24.22.2** / 12.2.2 |
| `node_modules` | **absent** | — |

CI selectors (unchanged): `ci.yml:23` and `verify.yml:58` use `["3.11", "3.13"]`;
`setup-python@v5` resolves the latest patch for each.

**Patch-drift observation:** the only local interpreter is **3.13.15 — exactly the baseline
interpreter** — so a local reproduction *would* be directly comparable. It is not possible because
pytest is missing. The CI selector `3.13` would resolve to the latest 3.13 patch (the local uv
index lists **3.13.18**), i.e. 3 patches ahead of the baseline. `3.11` baseline (3.11.18) matches
the latest 3.11 patch in the same index.

---

## 3. `docs/OPERATIONS_RUNBOOK.md` — hunk map

`git diff -U0` yields **8 hunks**, total **+52 / −23** (matches WP-05's reported diffstat).

| # | HEAD lines → worktree lines | ± | Section | Subject | Supporting evidence (verified now) |
|---|---|---|---|---|---|
| H1 | 200 → 200–204 | −1 / +5 | §4 قاعدة البيانات | Startup maintenance: `incremental_vacuum` only under `auto_vacuum`; its `OperationalError` swallowed inside `optimize()`; `quick_check` `DatabaseError` **not** swallowed → startup blocked | `bot/db.py:10009–10017` (`optimize` + `except sqlite3.OperationalError: pass`); `bot/db.py:9996–10001` (`quick_check` raises); `bot/db.py:10024–10054` (`run_startup_maintenance`: `except sqlite3.DatabaseError` → `log.error`, `integrity_ok=False`, `return False`) |
| H2 | 206–208 → 210–214 | −3 / +5 | §4 قاعدة البيانات | Clean shutdown order | `bot/app.py:385` `_post_shutdown`: `outbox_worker.stop` → `creation_worker.stop` → `completion_worker.stop` → `refresh_worker.stop` → `watcher.stop` → `notifier.stop` → `cancel_cleanup_tasks()` → `client.aclose()` → `db.checkpoint()` (failure ⇒ `warning`) → `db.close()`; `bot/db.py:10019` `checkpoint()` |
| H3 | 271–272 → 277–285 | −2 / +9 | §6 بوابة الانحدار | **Quality-workflow documentation**: `ci.yml` (main only) vs `verify.yml` (`agent/**`, `openhands-workspace-*`, manual `head_sha`), plus "no per-test timeout; warnings do not fail the gate" | `.github/workflows/ci.yml:5–7,20`; `.github/workflows/verify.yml:5–13,26,54,170`; `pytest.ini:1–4` (no `timeout`/`addopts`); `requirements-dev.txt` (no `pytest-timeout`) |
| H4 | 340–346 → 353–365 | −7 / +13 | §7 حدود الاحتفاظ | Retention policy rewritten to boundary-aware pruning | `bot/db.py:5253–5286` `prune_processed_updates(keep, boundary)`: `boundary is None → 0`; `keep is None` ⇒ delete all `update_id <= boundary`; `keep` ⇒ keep newest `keep` rows **within** `<= boundary` |
| H5 | 348–349 → 367–370 | −2 / +4 | §7 | "50,000 is not a safe window by itself; the boundary is what protects" | `bot/app.py:265` `handlers.PROCESSED_UPDATES_KEEP, boundary`; `bot/handlers.py:485` |
| H6 | 357–359 → 378–383 | −3 / +6 | §7 | Nature of the guarantee: pruned rows are `<= boundary`; poller resumes at `boundary+1` | `bot/polling.py:84–85`, `:208` (`boundary + 1`); `bot/db.py` boundary accessors |
| H7 | 395–397 → 419–424 | −3 / +6 | §7 | Risks/limits: the old in-memory experiment is marked historical; four prune tests cited | `tests/test_duplicate_update_dispatch.py:458,468,481,494` (`test_prune_noop_without_boundary`, `…removes_all_at_or_below_boundary`, `…never_deletes_above_boundary`, `…keep_window_applies_only_below_boundary`) |
| H8 | 410–411 → 437–440 | −2 / +4 | §7 | Source references (`acknowledgment_boundary`, `update_outcomes`, `polling`) | `bot/update_outcomes.py`, `bot/db.py` boundary API, `bot/polling.py` |

**Workflow vs non-workflow content:** only **H3** is quality-workflow documentation. **H1, H2,
H4–H8** are maintenance/shutdown/retention *factual corrections* to already-committed code
(`git show HEAD:bot/db.py | grep -c acknowledgment_boundary` → 6; `HEAD:bot/app.py` →
`cancel_cleanup_tasks` 2; `HEAD:bot/polling.py` → `boundary + 1` 2; no uncommitted `bot/` change).

**Separability:**

- `git diff -U0 | grep '^+' | grep -o "§[^ )]*"` → **empty**: no hunk cross-references another
  section, so no link breaks when hunks are applied alone.
- **H1, H2, H3 are individually self-contained.**
- **H4–H8 are one semantic unit.** H5/H6/H7/H8 depend on the boundary model introduced in H4;
  applying H4 alone would leave the old "after pruning the barrier forgets the id" text
  contradicting the new policy. They must move together.

### Proposal A — include the whole file (all 8 hunks)

- **Effect:** the runbook becomes fully consistent with committed Stage-3 code.
- **Evidence of correctness:** every claim mapped to source above; the same claims are covered by
  `tests/test_doc_code_parity.py` (16/16 assertions executed directly today, §4.1).
- **Risk:** the commit's subject widens from "quality workflow" to "quality workflow + runbook
  factual corrections". No uncommitted production behaviour is published.

### Proposal B — include only enumerated hunks

- **B1 (minimal, recommended if the owner wants a workflow-only commit):** apply **H3 only**.
  Pure quality-workflow documentation; references `docs/REGRESSION_GATE.md` and
  `.github/workflows/*`, both of which exist in the same tree. Remaining sections stay exactly as
  in `HEAD` (stale, but not a regression).
- **B2 (middle):** apply **H1 + H2 + H3**. Adds maintenance/shutdown doc-code parity; still
  leaves §7 at `HEAD` state.
- **Do not split H4–H8.**
- **Mechanics:** requires partial staging (`git add -p` / `git apply`) by the owner. **Not
  performed here** (read-only).

The owner decides; this report takes no position beyond the risk/evidence above.

---

## 4. Local validation — what ran and what did not

### 4.1 Ran (offline, no artifacts, no pytest)

| Check | Command | Result |
|---|---|---|
| Syntax parse of the **measured scope** (52 files: `bot/**/*.py` + `main.py`) | stdlib `ast.parse` | **52/52 parsed, 0 failures** |
| Measured-scope file count vs baseline doc | `bot/**/*.py` + `main.py` | **52 files**, `bot/web/*.py` = 9 → matches baseline §Scope |
| Baseline table vs machine markers | stdlib regex | identical: `3.13` 14237/15980, `3.11` 14226/15980 |
| Ratchet snippet identity | extract from both workflows | **identical** |
| Ratchet gate behaviour (current snippet) | execute against `/tmp` fixtures | equal → 0; +10 lines → 0; **−1 line → 1**; missing JSON → 2; malformed → 2; missing version row → 2 |
| Smoke membership | stdlib AST over `tests/*.py` | **6** decorators, exact expected set |
| CI-security assertions | importlib direct call, `tests/test_ci_workflow_security.py` | **11 passed, 0 failed, 1 skipped** (`tmp_path`/bandit) |
| Doc-code parity assertions | importlib direct call, `tests/test_doc_code_parity.py` | **16 passed, 0 failed** |
| Whitespace | `git diff --check` | exit 0 |

The importlib runs execute the real assertion functions but are **not** a pytest run and are not
presented as one.

### 4.2 NOT RUN (with exact reasons)

| Check | Status | Reason |
|---|---|---|
| Focused QW pytest runs (`test_coverage_ratchet.py`, `test_smoke_marker.py`, `test_verify_workflow_security.py`, WP-2 tests) | **NOT RUN** | `python -m pytest` → `No module named pytest`; `pip list` shows only `pip`; no user site; `find / -name pytest` → nothing. Installing is forbidden. |
| `pytest -m smoke --collect-only` (3.13 and 3.11) | **NOT RUN** | Same; plus `python3.11` absent. |
| Full suite | **NOT RUN** | Same. |
| Coverage measurement / re-baseline | **NOT RUN** | `coverage` and `pytest-cov` absent. |
| Python 3.11 validation | **NOT RUN** | Interpreter absent; `uv` would download it (network) — forbidden. |
| Frontend `node --test` | **NOT RUN (out of scope)** | Tests import only `node:*` builtins and repo files (technically runnable), but the task forbids Mini App tests. `npm run build`/`lint` additionally need `node_modules` (absent; install forbidden). |
| YAML parse | **NOT RUN** | PyYAML absent. Workflow facts rest on structural text checks. |
| Smoke tests executed | **NOT RUN** | Even fixture-free smoke modules fail to import (`tests/test_config.py` and `tests/test_bootstrap.py` import `pytest`). |

### 4.3 Coverage / patch-drift conclusion

- The measured source tree is **byte-identical to the baseline run** (no `bot/` or `main.py`
  change since measurement; 52 files; all parse). Under **3.13.15** the recorded
  `14237/15980` should therefore reproduce — but this is **inferred, not measured**.
- Under CI's resolved **3.13.18** the statement count is **unknown**. The baseline doc itself
  records an 11-line difference between *minor* versions (3.11 vs 3.13), so patch-level movement
  is plausible.
- **Recommendation (non-decreasing only):** if the first authorized CI run reports a different
  `covered/total`, re-measure with the documented command on that interpreter and **raise** the
  `python=3.13` marker. Never lower or weaken it (`COVERAGE-BASELINE.md:58–59`).
  No baseline file was touched by this task.

---

## 5. Consistency and allowlist drift

| Check | Result |
|---|---|
| Coverage baseline (doc table ↔ markers) | consistent |
| Ratchet snippet (ci ↔ verify) | identical |
| Ratchet test expectations vs workflows | consistent (tests assert `--cov=bot`, `--cov=main`, `json:coverage.json`, no `if`/`continue-on-error`) |
| Smoke marker registry + 6 decorators + guard `EXPECTED` | consistent (AST = guard set) |
| Docs vs workflows (timeouts 10/10 and 5/15/15, triggers) | consistent |
| Prior 26-path allowlist vs current status | **+1 path** (`OHB2-QW-P3-PUBLICATION-SCOPE-INVENTORY-…-REPORT-20261129.md`), **0 missing**; this P4 report is a further +1 |
| New unrelated paths | none |
| `bot/`/`main.py` drift | none |

Updated counts: 14 modified + 13 untracked = **27 paths** now; **28** after this report is added.
All remain QW-attributable (19 implementation + 8 evidence reports).

---

## 6. Prerequisite status

| Prerequisite | Status | Evidence |
|---|---|---|
| Owner authorization to stage/commit/push | **NOT GRANTED** | no instruction in this task; nothing staged |
| Local focused/full test validation | **BLOCKED** | pytest absent, installs forbidden |
| Local coverage reproduction | **BLOCKED** | coverage/pytest-cov absent |
| Python 3.11 validation | **BLOCKED** | interpreter absent |
| 3.13 patch-drift resolution | **PARTIAL** | local 3.13.15 == baseline, but no measurement; CI would use latest patch (3.13.18 per local index) |
| Gate fail-closed behaviour | **SATISFIED** | 6-case matrix executed with the shipped snippet |
| Baseline integrity (no weakening) | **SATISFIED** | table == markers; file unmodified (hash `615072b4…`) |
| No ignored artifacts staged | **SATISFIED** | `git diff --cached` empty |
| RUNBOOK inclusion scope | **OPEN** | owner decision between Proposal A and B (§3) |
| Remote branch existence | **UNVERIFIED** | no upstream; branch absent from local remote refs; no fetch allowed |

---

## 7. Limitations

- No dynamic Python validation of any kind (no pytest, no coverage, no 3.11).
- All prior test/coverage figures (4476/4479 passed; 89.09%/89.02%) are **historical,
  user-reported**; they were not reproduced here.
- YAML was not parsed; workflow statements are structural text observations.
- Remote/upstream state unverified (no fetch).
- Hunk-level staging was analysed, not performed.
- Frontend was not exercised (out of scope and dependency-free only for `node --test`).

---

## 8. Report creation status

`docs/reviews/OHB2-QW-P4-PREPUBLICATION-LOCAL-VALIDATION-AND-RUNBOOK-SCOPE-READ-ONLY-REPORT-20261129.md`
did not exist at preflight (`ls` → `No such file or directory`); it was created without
overwriting. This report is the **only** file written. No other file was edited, reformatted,
renamed or deleted; no installs, venvs, network, `gh`, or dispatch occurred.

---

## 9. Verdict

**BLOCKED** — advisory only, granting no publication or CI authority.

The static and consistency evidence is complete and green: all 8 RUNBOOK hunks are mapped and
verified against committed code, the coverage baseline and ratchet are internally consistent and
fail-closed, the smoke marker set is exact, and the 27-path working tree is fully QW-attributable
with no drift. What remains unverified is precisely what this task was asked to close: **local
test execution and coverage re-measurement**, impossible without `pytest`/`coverage`/Python 3.11,
and installing them is out of scope. Publication should not be treated as validated until either
an authorized environment runs the focused/full suite and a coverage measurement on the CI
interpreter, or the owner explicitly accepts CI-only validation.
