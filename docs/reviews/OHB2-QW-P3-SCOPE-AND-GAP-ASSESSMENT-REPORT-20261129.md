# OHB2-QW-P3 — Scope and Gap Assessment Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT`
**Type:** read-only assessment (no code, config, dependency, CI, or documentation change).
**Repository:** `TM-AEM/OpenHandBot`
**Clone:** fresh OpenHands workspace clone of `origin/main`.

> Provenance note: this report was produced in a *fresh* OpenHands conversation.
> No history from any earlier (oversized) conversation was imported. Every claim
> below is backed by a command run in this clone on 2026-11-29, or is explicitly
> marked as interpretation.

---

## 1. Facts — clean baseline of this clone

| Item | Value (verified in this session) |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Base HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Base tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Reflog | exactly 2 entries: `clone` then `checkout` (fresh clone, no local history) |
| Working tree at start | clean — no staged, unstaged, untracked, or deleted files |
| Python | 3.13.15 |
| pytest / pytest-asyncio / pyflakes | 9.0.3 / 1.3.0 / 4.0.3 |
| Node | v24.22.2 |

### 1.1 Baseline verification (before any change)

| Check | Command | Result |
|---|---|---|
| Static | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | 0 findings |
| Frontend | `node --test tests/frontend/*.test.js` | 272 pass / 0 fail |
| Python suite | `python -m pytest -q` | **4,424 collected → 4,423 passed, 1 failed, 77 warnings, 0 ResourceWarning, 339.27s** |

**The single failure is environment-dependent, not a repository defect.**
`tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` runs
`python -c "import main"` in a subprocess whose environment is forced to
`{"PATH": "/usr/bin:/bin", "HOME": <tmp>}`. In this sandbox the dependencies are
installed in the *user site* (`/home/openhands/.local/lib/python3.13/site-packages`);
replacing `HOME` drops that path, so `telegram` is not importable
(`ModuleNotFoundError: No module named 'telegram'`).

Proof that the manifest itself is import-sufficient: re-running the same isolated
`import main` with the user-site directory added to `PYTHONPATH` returns `returncode = 0`
with empty stderr. In CI (system/venv install, `HOME` irrelevant) this test is expected
to pass. It is recorded here as a pre-existing, environment-dependent failure and was
**not masked or modified**.

---

## 2. Facts — QW-P0 / QW-P1 / QW-P2 artifacts are absent from this clone

The task context describes QW-P0, QW-P1 and QW-P2 as previously accepted/completed.
**No artifact of that work exists in this clone or in any remote branch.** Evidence:

| Claimed work | Expected artifact | Verified state | Evidence |
|---|---|---|---|
| QW-P0 quality workflow + templates | contract doc / template files | absent | `git ls-tree -r HEAD \| grep -icE 'QW\|QUALITY-WORKFLOW'` → `0`; no remote branch has a matching file |
| QW-P1 pytest-timeout + warning policy | `pytest-timeout` pin; `filterwarnings` | absent | `requirements-dev.txt` has 0 matches for `pytest-timeout|pytest-cov|coverage`; `pytest.ini` contains only `asyncio_mode`, `testpaths`, `pythonpath` |
| WP-1 coverage baseline + ratchet (89.37%) | `pytest-cov`, `.coveragerc`, `cov-fail-under` | absent | no such config anywhere; `89.37` appears only inside a SHA fragment in an unrelated report |
| WP-2 DB thread-affinity guard | guard + tests | absent (delivered separately by this task's WP-2 phase) | `bot/db.py:1219` uses `sqlite3.connect(path, check_same_thread=False)` with no guard |
| WP-4 CI branch-trigger coverage | triggers beyond `main` | absent | `.github/workflows/ci.yml` triggers only `push`/`pull_request` on `main` |
| Historical test count 4,514 | — | not reproducible here | this clone collects 4,424 tests (90 fewer), consistent with the QW-P2 tests being absent |

Corroborating in-repo statements (the repository itself records the gaps):
- `docs/reviews/OHB2-WP07-DEF011-F02-OWNER-DECISION-BRIEFING.md:130` —
  "Suite has no `pytest-timeout`".
- `docs/audits/OHB2-WP07-DEF011-IMPLEMENTATION-PLAN.md:230` —
  "No thread-affinity assertion for SQLite".

> Coincidental string hits (`4514`, `89.37`, `thread-affinity`) were inspected and are
> line numbers or SHA fragments, not evidence of the missing work.

---

## 3. Facts — `AGENTS.md` alignment with the approved six-stage workflow

The approved integrated quality workflow has six stages:
1. preflight and requirements contract;
2. design and impact mapping;
3. test-first implementation where applicable;
4. risk-based verification;
5. code quality and simplification;
6. evidence-based delivery gate.

`AGENTS.md` does not reference this workflow. Measured against `AGENTS.md`:

| Stage | Presence in `AGENTS.md` |
|---|---|
| 1 preflight / requirements contract | absent (0 keyword matches) |
| 2 design / impact mapping | partial only (step "grep all usages" in §3.2) |
| 3 test-first | absent (§4 says "Consider test-driven development", not test-first) |
| 4 risk-based verification | absent (§7 is a generic verification list, no risk tiers) |
| 5 code quality / simplification | partial (§5 quality standards, no simplification pass) |
| 6 evidence-based delivery gate | partial (§7 DoD + §12 report format) |

Additional gaps:
- `AGENTS.md` §2 defines its own 8-step workflow, unrelated to the six stages.
- `AGENTS.md` contains no statement that a same-runtime self-check or sub-agent is
  **not** an independent review (0 matches for "independent review").
- `AGENTS.md` §1 command list has no coverage and no timeout/warning policy, matching
  the absence of those tools.

`README.md` and `docs/REGRESSION_GATE.md` are mutually consistent, but both describe
only the pre-QW gate (pyflakes, pip-audit, bandit, pytest, Node tests). They are
**not** a quality-workflow contract.

---

## 4. Interpretation — what this means for QW-P3

- The "clean main" baseline is real and healthy (4,423 passing; one environment-only
  failure). It is a sound base for re-baselining quality work.
- The QW program cannot be "continued"; it must be **re-established** on this clone.
  Historical completion claims are not evidence of current repository state.
- The highest-value, lowest-risk first delivery is WP-2 (thread-affinity guard): it is
  tests-only, needs no application change, and closes a real single-owner SQLite risk.
  This task delivers exactly that (see the companion WP-02 implementation report).
- Remaining QW work stays out of scope here by instruction: QW-P0 docs/templates,
  QW-P1 timeout/warning policy, WP-1 coverage ratchet, WP-4 CI triggers, WP-5 docs.

### 4.1 Re-baselining recommendations (proposed, not executed)

1. **QW-P0 redo:** add the six-stage quality-workflow contract + templates under
   `docs/` (a single source of truth), and link it from `AGENTS.md`.
2. **QW-P1 redo:** pin `pytest-timeout`, add `addopts`/`timeout` and a warning policy
   in `pytest.ini`; record the baseline warning count (77 in this clone).
3. **WP-1 redo:** add `pytest-cov` with a measured baseline (line coverage) and a
   ratchet threshold; expose it in CI.
4. **WP-2:** delivered by this task (tests-only guard). Do not claim runtime enforcement
   beyond what the tests prove.
5. **WP-4 redo:** extend CI triggers to `agent/*` (or equivalent) if the owner wants
   branch CI.
6. **AGENTS.md alignment:** add an explicit mapping to the six stages and the
   "self-check ≠ independent review" rule; update §1 commands when tooling lands.
7. Preserve the architecture constraints unchanged: one bot + ASGI process, one
   authoritative SQLite owner, existing outbox/workers only, no backup feature, no
   exactly-once claim, Autopush disabled.

---

## 5. Scope boundaries honoured by this assessment

- The assessment was read-only: no file was created or modified during the audit.
- No application code, dependency, CI workflow, `AGENTS.md`, `.agent/PROGRESS.md`, or
  Mini App change was made by the assessment.
- No production DB/secrets or external Telegram/OpenHands/provider calls were made.
- No CI run is claimed. No push, PR, merge, release, or deploy was performed.
- No historical local result is claimed as present in this clone.

The two reports delivered by this task are the only files added:
`docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md` and
`docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md`,
plus the two WP-2 test modules (see the implementation report).
