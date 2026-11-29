# OHB2-QW-P3-WP04 — CI Branch-Trigger Coverage (D4) Implementation Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-REBASELINE`
**Decision:** D4 (owner-approved) — add `openhands-workspace-*` to `verify.yml` push
branch triggers, preserving `agent/**` and all other workflow behaviour.
**Environment:** the same OpenHands workspace that contains the completed WP-2 files
(no new clone, no workspace recreation).
**Verdict:** **DONE_WITH_NOTES**

---

## 1. Base / head / tree

| Item | Value |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Base HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Base tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Head HEAD | unchanged — `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Head tree | unchanged — `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Python / pytest / pytest-asyncio / pyflakes / PyYAML / Node | 3.13.15 / 9.0.3 / 1.3.0 / 4.0.3 / 6.0.4 / v24.22.2 |

**Preflight finding:** on this tree D4 was **not** implemented — `verify.yml` pushed only
on `agent/**`. It was therefore implemented here (not duplicated).

---

## 2. Quality workflow applied (six stages)

1. **Preflight / requirements contract** — read `AGENTS.md`, `docs/REGRESSION_GATE.md`,
   `.github/workflows/verify.yml`, `.github/workflows/ci.yml`, and
   `tests/test_verify_workflow_security.py`; audited the working tree; confirmed the four
   WP-2 untracked files are present.
2. **Design / impact mapping** — one trigger list in `verify.yml`; one structural
   validator (`validate_workflow`) and one CI-leakage guard (`_ci_errors`) in the
   existing security test. No other workflow touched.
3. **Test-first** — the tests were extended first and failed (3 targeted failures), then
   the workflow was changed and they passed (see §4).
4. **Risk-based verification** — focused, affected, full suite, YAML parsing, static,
   SAST, SCA, whitespace.
5. **Bounded simplification** — one added YAML line; tests reuse the existing extractor.
6. **Evidence-based delivery gate** — this report. No independent review was claimed
   (same-runtime self-check is not independent review).

---

## 3. Workflow diff (minimal, one line)

```diff
--- a/.github/workflows/verify.yml
+++ b/.github/workflows/verify.yml
@@ -4,6 +4,7 @@ on:
   push:
     branches:
       - "agent/**"
+      - "openhands-workspace-*"
   workflow_dispatch:
     inputs:
       head_sha:
```

Preserved unchanged (verified by YAML parse and diff): `workflow_dispatch` with required
`head_sha` string input, `permissions: contents: read`, `concurrency` group/cancel,
jobs `validate`/`python`/`frontend`, all steps and `run:` scripts, Python 3.11/3.13
matrix, Node 24. `git diff -- .github/workflows/ci.yml` is empty — **ci.yml was not
edited**.

---

## 4. Test-first evidence and test changes

`tests/test_verify_workflow_security.py` (tracked, +34 lines, 22 → 27 tests):

- `validate_workflow` now emits `push trigger does not cover openhands-workspace-*`
  when the pattern is absent.
- `_ci_errors` now emits `ci.yml now contains openhands-workspace …` if the pattern
  leaks into `ci.yml`.
- New tests:
  - `test_push_trigger_covers_workspace_branches`
  - `test_push_trigger_keeps_agent_and_workspace_patterns`
  - `test_workspace_pattern_does_not_leak_into_ci`
  - one negative-control case (`VERIFY` with the workspace line removed → validator
    rejects it)
  - `test_negative_control_rejects_workspace_leak_into_ci`

**Red → green:**

| Stage | Command | Result |
|---|---|---|
| Red (tests first, workflow unchanged) | `pytest -q tests/test_verify_workflow_security.py` | **3 failed, 24 passed** — `test_validator_accepts_the_real_workflow`, `test_push_trigger_covers_workspace_branches`, `test_push_trigger_keeps_agent_and_workspace_patterns` |
| Green (after workflow change) | `pytest -q tests/test_verify_workflow_security.py` | **27 passed** (0.08s) |

---

## 5. Verification (exact commands and results)

| Check | Command | Result |
|---|---|---|
| YAML parse (both) | `yaml.safe_load` on `verify.yml` and `ci.yml` | both parse as dict; `verify.push.branches == ["agent/**", "openhands-workspace-*"]`; triggers `push` + `workflow_dispatch`; `permissions contents: read`; concurrency present; jobs `validate/python/frontend`; `ci` triggers `pull_request` + `push`, jobs `test/frontend` |
| Focused security tests | `pytest -q tests/test_verify_workflow_security.py` | **27 passed** |
| Affected tests | `pytest -q tests/test_verify_workflow_security.py tests/test_ci_workflow_security.py tests/test_review_branch_sha.py tests/test_review_ci_jobs.py tests/test_review_resolver.py` | **94 passed** (3.60s) |
| Full Python suite | `python -m pytest -q` | **4,450 collected → 4,449 passed, 1 failed, 77 warnings, 0 ResourceWarning** (356.95s) |
| Static | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | 0 findings |
| SAST | `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **0 High severity** |
| SCA | `python -m pip_audit -r requirements-dev.txt` | No known vulnerabilities found |
| Whitespace | `git diff --check` | clean |

**Baseline → after:** WP-2 state was 4,445 collected / 4,444 passed / 1 failed / 77
warnings. After WP-4: 4,450 collected / 4,449 passed / 1 failed / 77 warnings. Delta
+5 tests (+5 passed). Error count unchanged at 1 (same pre-existing,
environment-dependent failure).

**Pre-existing failure (unchanged, not masked):**
`tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` fails
only because the test forces `HOME` to a temp dir, dropping the user-site where
dependencies are installed in this sandbox. It is expected to pass in CI and was not
modified or skipped.

---

## 6. Changed files

| File | Type | Change |
|---|---|---|
| `.github/workflows/verify.yml` | tracked, modified | +1 line: `- "openhands-workspace-*"` under `push.branches` |
| `tests/test_verify_workflow_security.py` | tracked, modified | +34 lines: workspace-pattern assertions, CI-leak guard, 2 negative controls |
| `docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-IMPLEMENTATION-REPORT-20261129.md` | new, untracked | this report |

No application code, dependency, `AGENTS.md`, `.agent/PROGRESS.md`, Mini App, `ci.yml`,
or other workflow was changed.

---

## 7. Preserved WP-2 files (untouched)

The four WP-2 untracked files were present at preflight and were **not** opened for
writing during WP-4. SHA-256 fingerprints (for future comparison):

```
4c38bbc4bd63a1a58b8624fc4ee0948b0fde161bec2b846eb5fe75a8164efb1d  tests/test_db_thread_affinity.py
85a6167fc4a487d0d920097a1a2237c6782015ba752667010e749c9358ec4c8b  tests/test_reaper_thread_affinity.py
0265c2d85ac7ee9edd92cd3b09413161c4f422651a7b0959008ba5cba5a80f51  docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md
64f4b834c28900bdef56b92711f9d2e80ffaa886df8841d6fcd545954b11e6af  docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md
```

WP-2 tests still pass unchanged: `pytest -q tests/test_db_thread_affinity.py
tests/test_reaper_thread_affinity.py` → **21 passed**.

---

## 8. Limitations (honest)

- **CI was not run.** No push is authorized, so the `verify.yml` change is verified by
  static parsing and structural tests only, not by a live GitHub Actions run.
- GitHub's branch-glob semantics are assumed: `openhands-workspace-*` matches
  `openhands-workspace-<suffix>` within a single path segment. This is standard GitHub
  Actions filter behaviour but was not exercised against the live service.
- The structural extractor in the test is a purpose-built subset parser (no YAML parser
  is a project dependency); a full YAML parse is also performed via the transitively
  installed PyYAML when available (it was available: 6.0.4).
- Node/frontend tests were not run (no frontend change).
- Stale wording about branch coverage in older docs was intentionally left for the
  separately scoped WP-5.

---

## 9. Final working-tree state

| Category | State |
|---|---|
| Staged | none |
| Unstaged (tracked modifications) | `.github/workflows/verify.yml`, `tests/test_verify_workflow_security.py` |
| Untracked | the four WP-2 files + this WP-4 report |
| Deleted | none |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` (unchanged) |

No reset/clean/switch/stash, no staging, commit, push, PR, merge, deploy, release, or
Autopush was performed.

---

## 10. Verdict

**DONE_WITH_NOTES.**
D4 is implemented as a one-line `verify.yml` change with `agent/**` retained; the
existing security suite now enforces the workspace pattern and forbids leakage into
`ci.yml`; focused, affected, and full suites are green except the known
environment-dependent manifest failure. Notes: CI was not run (no push authorized), and
GitHub glob semantics were not exercised live. Local completion is **not** publication
permission. Stop after WP-4.
