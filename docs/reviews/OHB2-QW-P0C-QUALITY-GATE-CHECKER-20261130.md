# OHB2-QW-P0C — Quality Gate Checker (2026-11-30)

**Task ID:** `OHB2-QW-P0C-QUALITY-GATE-CHECKER`
**Verdict:** **`DONE`** (implementation, evidence class `E1`)
**Deliverable:** `tools/check_quality_gates.py` — 6/6 gates pass on the current tree; 10/10 injected violations detected

> This report is not a test-suite run, not CI, not an independent review, not owner
> acceptance and not publication. No pytest exists in this environment.

---

## 1. Baseline Git state

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 20 / 16 |
| `git diff --shortstat` | `1571 insertions(+), 87 deletions(-)` |
| Pre-existing untracked manifest | captured to `/tmp/qw_p0c_baseline_untracked.txt` (16 entries) before any edit |

Sources re-read: `AGENTS.md` §1 and §9, `docs/quality/QUALITY-WORKFLOW.md` (all 12 sections), the four templates, `requirements.txt`, `requirements-dev.txt`, and the QW-P0B report/tracker entries.

---

## 2. Design

### 2.1 Constraints honoured

| Requirement | Implementation |
|---|---|
| Standard library only | imports: `__future__, argparse, dataclasses, json, pathlib, re, sys, typing` (verified against `sys.stdlib_module_names`) |
| Deterministic | identical byte output across two consecutive runs (verified with `diff -q`) |
| Offline | no socket, no `urllib`, no subprocess |
| Read-only at runtime | only `read_text`, `is_file`, `iterdir`, `stat`; temp-tree sha256 snapshots unchanged before/after (§4) |
| Safe from any working directory | root discovered by walking up from `__file__` until `AGENTS.md` **and** the contract are present; `--root PATH` overrides |
| Actionable diagnostics | every finding prints `gate`, `path`, `line` where the check is positional, and a message naming the expected declaration |
| No brittle snapshots / no silent skips | structural checks (headings, tables, requirement parsing); a missing required file is a finding, never a skip |
| No false positives from examples | only `python -m` invocations and pytest plugin flags inside `AGENTS.md` §1 are gated; OS tools are reported but not gated |

### 2.2 Gate map

| Gate | Mechanism |
|---|---|
| **G1** | Parses `^### Stage N — Title$` headings from the contract; requires each of the six canonical titles once, with the exact expected name prefix |
| **G2** | Requires the four template files (non-trivial size), rejects any extra `.md`, and requires the contract to contain `templates/<name>` for each |
| **G3** | Requires the contract path inside `AGENTS.md`, the normalised phrase `self-review is not independent review`, and the strings `separate identity` and `read-only`; re-checks the same rules in the contract itself so the authority cannot silently drop them |
| **G4** | Parses `AGENTS.md` §1 into lines, extracts `pythonN -m module`, maps module → distribution, treats `sys.stdlib_module_names` as satisfied, follows `-r requirements.txt` includes, and detects pytest plugin flags (`--cov`, `--timeout`, `--benchmark`, `--numprocesses`…) that need an undeclared plugin. Recognises `node`, `gh`, `sh`, `pip` as OS tools and reports them as notes |
| **G5** | Parses markdown link targets in the contract, the four templates and `AGENTS.md`; skips `http(s)`, `mailto:` and anchors; resolves the rest relative to the containing file and reports the link's line number |
| **G6** | Derives the allowed vocabulary from contract §8, requires `DONE`/`PARTIAL`/`BLOCKED`/`UNVERIFIED`, requires a review-gate status token, requires the `E6`/`E7`/`E8` rows (review ≠ acceptance ≠ publication), and rejects status values on `Status:`-shaped lines that the contract does not define, plus a fixed set of competing lifecycle words (`OPEN`, `CLOSED`, `RESOLVED`, `WONTFIX`, …) |

Exit contract: `0` all gates pass, `1` any finding, `2` repository root not found.

---

## 3. Results on the current tree

```text
$ python3 tools/check_quality_gates.py
G1 PASS  six workflow stages are defined in the contract
  note: 6 stage headings parsed
G2 PASS  exactly four templates exist and are referenced by the contract
G3 PASS  AGENTS.md links the contract and states the independence rule
G4 PASS  Python tooling in AGENTS.md section 1 is declared in requirements
  note: 5 `python -m` invocations checked against 12 declared distributions
  note: OS tools referenced (not Python dependencies, not gated): gh, node, pip, sh
G5 PASS  documentation links resolve to existing files
  note: 15 relative links resolved
G6 PASS  status vocabulary is consistent with the contract
  note: contract defines 7 status tokens

quality gates: OK
EXIT=0
```

Also verified: run from `/tmp` gives the same result (`EXIT_FROM_TMP=0`); `--root /tmp/definitely-not-a-repo` exits `2`; `--json` returns `ok=true` with gates `G1..G6`.

---

## 4. Validation matrix (negative controls in disposable copies)

Harness: `/tmp/qw_p0c_negative.py` (not added to the repository). Each case copies only
`AGENTS.md`, `docs/quality/`, `requirements.txt`, `requirements-dev.txt` into a fresh
`tempfile.mkdtemp()`, applies one mutation, runs the checker with `--root`, and compares a
sha256 snapshot of the copy before and after.

| # | Gate | Injected violation | Exit | Diagnostic (actual) | Tree unchanged |
|---|---|---|---|---|---|
| 1 | G1 | `### Stage 4 —` → `### Step 4 —` | 1 | `stage 4 heading ('Stage 4 — Risk-based verification') is missing` | yes |
| 2 | G2 | delete `templates/02-implementation-plan.md` | 1 | `docs/quality/templates/02-implementation-plan.md: template is missing` | yes |
| 3 | G2 | rewrite every `templates/04-independent-review.md` reference to `templates/04-review.md` | 1 | `contract does not reference 'templates/04-independent-review.md'` | yes |
| 4 | G2 | add `templates/05-extra.md` | 1 | `docs/quality/templates: unexpected extra templates: 05-extra.md` | yes |
| 5 | G3 | replace the independence sentence in `AGENTS.md` | 1 | `AGENTS.md: missing the rule 'Self-review is NOT independent review'` | yes |
| 6 | G4 | add `python -m pytest -q --timeout=30` to §1 | 1 | `AGENTS.md:33: pytest flag '--timeout' needs plugin distribution 'pytest-timeout', not declared in requirements-dev.txt or requirements.txt` | yes |
| 7 | G4 | add `python -m nonexistent_probe_tool` to §1 | 1 | `AGENTS.md:33: \`python -m nonexistent_probe_tool\` needs distribution 'nonexistent-probe-tool', not declared …` | yes |
| 8 | G5 | link `templates/01-task-intake.md` → `templates/99-missing.md` | 1 | `docs/quality/QUALITY-WORKFLOW.md:57: link target 'templates/99-missing.md' does not exist` | yes |
| 9 | G6 | template 4 status `INDEPENDENT_REVIEW_BLOCKED` → `CLOSED` | 1 | `docs/quality/templates/04-independent-review.md:74: status 'CLOSED' is not defined in the contract` | yes |
| 10 | G6 | contract §8 `DONE` row → `COMPLETE` | 1 | `status vocabulary lacks: DONE` | yes |
| — | all | **positive control** (unmodified copy) | **0** | `quality gates: OK` | yes |

Harness result: **ALL PASS** (10/10 negative, 1/1 positive). All temporary copies were
removed; nothing outside the repository was left behind.

---

## 5. Checks actually run

| Check | Command | Result |
|---|---|---|
| Checker on current tree | `python3 tools/check_quality_gates.py` | exit 0, 6/6 PASS |
| Working-directory independence | same, run from `/tmp` with an absolute path | exit 0 |
| Root failure path | `--root /tmp/definitely-not-a-repo` | exit 2, explicit error |
| JSON mode | `--json` piped through `json.load` | valid, `ok=true`, six gates |
| Determinism | two runs compared with `diff -q` | identical |
| Syntax | `ast.parse` + `compile()` in memory (no bytecode written) | OK |
| Stdlib-only imports | AST scan vs `sys.stdlib_module_names` | all stdlib |
| Whitespace | `git diff --check` | clean |
| No runtime writes | `git status --porcelain --ignored` before/after; `tools/` listing | `ignored=8` unchanged, no `__pycache__` |
| `pyflakes` / pytest / CI | not run | **UNVERIFIED** — not installed, and not authorized |

---

## 6. Changed files

| Path | Change | SHA-256 |
|---|---|---|
| `tools/check_quality_gates.py` | new, 524 lines | `5a789d07f25ca386a980daedfaa0e137b1b3f9bb5b0e5888e3542f6dc43c5c49` |
| `AGENTS.md` | +2 lines (invocation in the quality block) | `630f44984f0bd8c1af3188fa9b6f7f0b3df4a7438513b801b49d5fec5a2f78aa` |
| `docs/quality/QUALITY-WORKFLOW.md` | +25 lines (§11.1 machine-checkable gates) | `59567ae985a57c63248c44af402b24f5f9adc6a4ad9153f12aa1cc7c1dd24dee` |
| `.agent/PROGRESS.md` | append-only tracker block | — |
| `docs/reviews/OHB2-QW-P0C-QUALITY-GATE-CHECKER-20261130.md` | this report | — |

No application source, test, workflow, configuration, dependency or Mini App file was touched.

---

## 7. Final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified / untracked | 20 / 16 | 20 / 18 (+2: this report and `tools/check_quality_gates.py`) |
| `git diff --shortstat` | `1571 insertions(+), 87 deletions(-)` | `1582 insertions(+), 87 deletions(-)` (+11: 2 in `AGENTS.md`, 9 in the tracker block) |

---

## 8. Limitations

| # | Limitation |
|---|---|
| 1 | **`E1` only.** A green run proves the documentation contract is internally consistent; it says nothing about behaviour, tests or deployment |
| 2 | G4 maps `python -m` modules and pytest plugin flags only. A tool invoked as a bare script (`python some_tool.py`) or via a wrapper is not gated |
| 3 | G6's "competing status" rule is a curated word list plus `Status:`-line parsing. A template could still introduce a novel status word on a non-`Status` line |
| 4 | G5 resolves relative links only; anchors and remote URLs are not followed (deliberately — no network) |
| 5 | The checker file is 524 lines, slightly above the 500-line guideline; splitting it would create extra modules for a single-purpose CLI and was avoided deliberately |
| 6 | `pyflakes` was not run on the new tool (not installed); syntax and import checks are the available substitute |

---

## 9. Final state confirmation

| Statement | Value |
|---|---|
| Pre-existing untracked files preserved | `comm -13` against the baseline manifest produced **no missing entries** |
| Ignored files | 8, unchanged (no `__pycache__`, no caches created) |
| Staged / deleted | 0 / 0 |
| Git publication | **none** — no commit, push, PR, merge, deploy, CI run or API call |
| Mini App / frontend | **untouched** — `tests/frontend/`, `web/` and any Mini App asset are outside the diff |
| Independent review / owner acceptance | **not performed / not granted** |
