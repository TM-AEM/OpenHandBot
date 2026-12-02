# OHB2-QW-P0B — Quality Workflow Contract and AGENTS Alignment (2026-11-30)

**Task ID:** `OHB2-QW-P0B-QUALITY-WORKFLOW-CONTRACT-AND-AGENTS-ALIGNMENT`
**Mode:** documentation and governance only — no code, test, workflow, config or dependency change
**Verdict:** **`DONE` (documentation class only)** — see §8 for what this does **not** establish

> This report claims documentation completion. It does **not** claim pytest, CI,
> independent review, owner acceptance or publication.

---

## 1. Sources inspected

| Source | What was taken from it |
|---|---|
| `AGENTS.md` (pre-edit) | Existing rules, §1 commands, §2 workflow, §7 DoD, §12 report format |
| `docs/quality/` | Confirmed only `COVERAGE-BASELINE.md` existed (QW-P0 absent) |
| `requirements-dev.txt` | Declared toolchain: pytest 9.0.3, pytest-asyncio 1.3.0, pytest-cov 7.1.0, pyflakes 4.0.3, pip-audit 2.10.1, bandit 1.9.4 |
| `pytest.ini` | `asyncio_mode`, `testpaths`, `pythonpath`, `smoke` marker — **no** timeout, **no** `filterwarnings` |
| `.agent/PROGRESS.md` | Current task states, blocked items, QW history |
| `docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md` | The six-stage definition and the AGENTS.md gap analysis |
| `docs/reviews/OHB2-PHASE1-BACKLOG-RECONCILIATION-AND-NEXT-WORKPACKAGE-20261130.md` | Package selection, discrepancies D1–D5 |
| `docs/reviews/OHB2-R7-WP03-D05-*` reports | D-05/FIND-02 blocked status and provenance discipline |

### 1.1 Discrepancy reconciliation

The brief described QW-P0 as "accepted and verified". Current repository evidence is
authoritative and shows otherwise: `docs/quality/` held one file and `AGENTS.md`
contained zero references to the six-stage workflow. This task closes that gap rather
than assuming it was closed.

---

## 2. Deliverables

### 2.1 `docs/quality/QUALITY-WORKFLOW.md` (291 lines)

| Section | Content |
|---|---|
| §1 | Purpose and relationship to `AGENTS.md` |
| §2 | Standing order: Phase 1 closure before Phase 2 independent review |
| §3 | The six stages, each with purpose, inputs, permitted actions, outputs/evidence, exit criteria, BLOCKED/PARTIAL handling, plus risk tiers |
| §4 | Evidence classes `E0`–`E8` and the seven non-promotion rules |
| §5 | Independence rule (separate identity, read-only, pinned target, traceable findings, disposition, blocked-review status) |
| §6 | Authorization boundaries table and standing architecture constraints |
| §7 | Git baseline/final reporting and preservation rules |
| §8 | Status vocabulary (`DONE`/`PARTIAL`/`BLOCKED`/`UNVERIFIED`, review statuses) |
| §9 | Blocked items: `WP-03/D-05`, `FIND-02`, provenance discipline |
| §10 | Template index |
| §11 | Command reality table (what is declared vs. available) |
| §12 | Maintenance rule |

The six stage names are the existing project terms, not a new lifecycle:

1. Preflight and requirements contract
2. Design and impact mapping
3. Test-first implementation where applicable
4. Risk-based verification
5. Code quality and simplification
6. Evidence-based delivery gate

### 2.2 Template manifest (exactly four)

| # | Path | SHA-256 | Lines | Supports |
|---|---|---|---|---|
| 1 | `docs/quality/templates/01-task-intake.md` | `a40880fc917a3337b9eb2bec8d59df251de655ecc7af23394195bbcc8e2e31d3` | 80 | Stage 1 |
| 2 | `docs/quality/templates/02-implementation-plan.md` | `8266d6c7238d1854b3397fcfb85b8aebdf1b074af010c0b0ad49e6c19e815394` | 61 | Stage 2 (+ Stage 3 planning) |
| 3 | `docs/quality/templates/03-verification-evidence.md` | `2817df14f492ebea847727c1819f86e86d4e511e0cd8078e6183bb6995c4f2c1` | 77 | Stages 4 and 6 |
| 4 | `docs/quality/templates/04-independent-review.md` | `b7b1eac39251cfb0c9927f6df8b76158119bb6ed8e7e10a7d3e10e4ea5723a91` | 80 | Phase 2 / `E6` |

No fifth template was created. Field overlap was checked: intake owns identity/scope/
authorization/baseline/criteria; plan owns impact/risk/phases/test plan; verification owns
evidence matrix/manifest/final Git/gate; review owns identity separation/findings/
disposition/acceptance. Each template links back to `../QUALITY-WORKFLOW.md`.

---

## 3. `AGENTS.md` changes (19 insertions, 0 deletions)

| # | Location | Change |
|---|---|---|
| 1 | After the priority paragraph | New "Quality workflow (mandatory)" block: link to the contract, six-stage table, evidence-class summary, explicit "Self-review is NOT independent review", Phase 1 → Phase 2 order, D-05/FIND-02 blocked note |
| 2 | §1 | Added `Coverage:` command line (`--cov=bot --cov=main --cov-report=term`) because `pytest-cov` is pinned and CI enforces the ratchet |
| 3 | §7 | Added one DoD bullet requiring the evidence-class and independence rules |

No other section was rewritten. All pre-existing safety, Git and reporting rules are
intact.

### 3.1 §1 command-by-command evidence

| Documented command | Target exists | Declared in | Evidence |
|---|---|---|---|
| `pip install -r requirements-dev.txt` | `requirements-dev.txt` (OK) | — | file present; it includes `requirements.txt` |
| `python -m pytest -q` | `tests/` (OK) | `pytest==9.0.3` | `requirements-dev.txt:2` |
| `node --test tests/frontend/*.test.js` | `tests/frontend/` with `*.test.js` | Node runtime | `node --version` → `v24.22.2` |
| `python -m pytest -q --cov=bot --cov=main --cov-report=term` (**new**) | `bot/`, `main.py` (OK) | `pytest-cov==7.1.0` | `requirements-dev.txt:6`; CI ratchet `ci.yml:56-90` |
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | all paths OK | `pyflakes==4.0.3` | `requirements-dev.txt:7` |
| `python -m pip_audit -r requirements-dev.txt` | OK | `pip-audit==2.10.1` | `requirements-dev.txt:9` |
| `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | all paths OK | `bandit==1.9.4` | `requirements-dev.txt:10` |
| `python main.py` / `sh start.sh` | both OK | — | files present |
| `gh run list --repo TM-AEM/OpenHandBot --workflow ci.yml` | `.github/workflows/ci.yml` OK | GitHub CLI | `gh` present at `/usr/bin/gh` |

**Removed:** nothing. **No `pytest-timeout` and no `--timeout` appear** anywhere in
`AGENTS.md` (verified by grep), because the plugin is not declared in
`requirements-dev.txt` and no `timeout` option exists in `pytest.ini`.

**Not added:** no dependency, no CI change, no new tool claim.

---

## 4. Validation (documentation/structure class only)

| Check | Command | Result |
|---|---|---|
| Contract exists | `ls docs/quality/QUALITY-WORKFLOW.md` | OK (291 lines) |
| Exactly four templates | directory listing | 4 files, no extras |
| All six stage names present | scripted substring check | 6/6 PASS |
| Evidence classes `E0`–`E8` defined | scripted check | 9/9 PASS |
| Independence statement present | exact-string check | PASS |
| `INDEPENDENT_REVIEW_BLOCKED` defined | check | PASS |
| D-05/FIND-02 recorded as blocked | check | PASS |
| Relative links resolve (6 files) | regex + `os.path.exists` | 0 broken |
| Each template links the contract | check | 4/4 PASS |
| `AGENTS.md` links contract, maps six stages, prohibits self-review | check | PASS |
| `AGENTS.md` has no `pytest-timeout` / `--timeout` | grep | PASS |
| §1 target paths exist | 8 path checks | 8/8 PASS |
| Declared packages present | 6 package checks | 6/6 PASS |
| `pytest.ini` has no timeout option | check | PASS |

**Not run, by design:** `pytest`, any installation, any venv, any network call, any CI
dispatch, any Git mutation.

---

## 5. Task-owned changed-file manifest

| Path | Type | Status |
|---|---|---|
| `docs/quality/QUALITY-WORKFLOW.md` | new | `267dc5b86a16e465900e551a02a59f5e16563cd4af2d44778f9019ba5c741a22` |
| `docs/quality/templates/01-task-intake.md` | new | `a40880fc…` |
| `docs/quality/templates/02-implementation-plan.md` | new | `8266d6c7…` |
| `docs/quality/templates/03-verification-evidence.md` | new | `2817df14…` |
| `docs/quality/templates/04-independent-review.md` | new | `b7b1eac3…` |
| `AGENTS.md` | modified (+19/−0) | `e3600c1e7025bcc55bc49bb474c183d6e78c875fa07b174563cb1dc8ee4017c0` |
| `docs/reviews/OHB2-QW-P0B-…-20261130.md` | new (this report) | declared artifact |

No source, test, workflow, runtime config, schema, manifest or Mini App file was touched.

---

## 6. Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| `HEAD@{0}` | `1296e153…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified | 19 | 20 (`AGENTS.md` added) |
| Untracked | 6 | 12 (contract, 4 templates, this report, plus the 6 pre-existing) |
| `git diff --shortstat` | `1527 insertions(+), 87 deletions(-)` | `1546 insertions(+), 87 deletions(-)` (+19, all `AGENTS.md`) |

### 6.1 Preservation proof

The 19 pre-existing modified files and the 6 pre-existing untracked files are unchanged:
the diffstat delta is exactly the 19 added `AGENTS.md` lines, and `git status` lists
exactly 25 non-task entries (19 modified + 6 untracked) — identical to the baseline set.
`.openhands/`, `.coverage`, `.pytest_cache/` and all `__pycache__/` directories were not
touched. No Git mutation of any kind occurred.

---

## 7. Remaining gaps

| Gap | Status |
|---|---|
| QW-P1 (`pytest-timeout` + warning policy) | still absent; needs an environment where the plugin can be installed and verified |
| QW-P0 contract is **documentation only** — no enforcement mechanism | policy is now written; compliance is a review-time check |
| `AGENTS.md` §1 still documents pytest commands that cannot run in this container | expected; installation is not authorized here |
| Templates untested in practice | first real use will be the next task's intake |
| `.agent/PROGRESS.md` not updated | deliberate: the task restricted task-owned paths to `docs/quality/**` and `AGENTS.md`; this report is the record |

---

## 8. What this does not establish

| Claim | Status |
|---|---|
| pytest / full suite | **not run** — `UNVERIFIED` |
| CI | **not run** — no dispatch, no push |
| Independent review | **not performed**; this is an author self-check (`E0`/`E1`) |
| Owner acceptance | **not granted** |
| Publication / deployment | **not performed** |

The `DONE` verdict covers the documentation deliverables at evidence class `E0`/`E1` only,
which is the class the acceptance criteria were written at.

---

## 9. Next eligible action

`OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY` — but only in an environment where
`pytest-timeout` can be installed and the suite can be run; otherwise it would land
`UNVERIFIED`. The alternative next step is the series-A `F-09` documentation correction
notice, which is also `E0`-class and locally actionable.
