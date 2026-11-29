# OHB2-QW-P3-WP05 — Quality Documentation Rebaseline Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-WP05-QUALITY-DOCUMENTATION-REBASELINE`
**Type:** documentation-only correction (no application code, tests, dependencies,
`pytest.ini`, workflow YAML, `AGENTS.md`, `.agent/PROGRESS.md`, or Mini App changes).
**Environment:** same OpenHands workspace containing WP-2 and WP-4 work (no clone/switch).
**Verdict:** **DONE_WITH_NOTES**

---

## 1. Baseline state (before any edit)

| Item | Value |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Base HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Base tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Staged | none |
| Unstaged (tracked) | `.github/workflows/verify.yml`, `tests/test_verify_workflow_security.py` (WP-4) |
| Untracked | four WP-2 files + WP-4 report |
| Deleted | none |
| Python / pytest / pytest-asyncio / pyflakes / PyYAML / Node | 3.13.15 / 9.0.3 / 1.3.0 / 4.0.3 / 6.0.4 / v24.22.2 |

Pre-edit SHA-256 of the three target docs: `73db8009…` (REGRESSION_GATE),
`14a7c422…` (README), `89b3441c…` (RUNBOOK).

---

## 2. Critical preflight findings (task assumptions vs. reality)

Three claims in the task brief do **not** hold on this tree. Per `AGENTS.md`
("if a documented claim cannot be verified, qualify or remove it rather than guess"),
they were **not fabricated**:

| Task assumption | Verified reality | Action |
|---|---|---|
| Six target docs exist | `docs/quality/WORKFLOW.md`, `docs/quality/RISK-MAP.md`, `docs/quality/TEST-RUNTIME-POLICY.md` are **absent** — `docs/quality/` does not exist in the working tree **or in `HEAD`** (`git ls-tree -r HEAD \| grep docs/quality` → empty) | **Not created.** Authoring them would require inventing policy (risk map, workflow) and would violate "smallest necessary edits" / "do not create duplicate policy documents". Documented here instead. |
| `pytest-timeout==2.4.0`, `timeout=120`, `signal` method is the policy | `requirements-dev.txt` has **no** `pytest-timeout`; `pytest.ini` has **no** `timeout`/`filterwarnings`/`addopts`; `pytest-cov` absent too | Documented as **not implemented locally** (target/aspirational only), never as an active policy. |
| "H1–H4" are documented in these docs | Zero `H1`–`H4` occurrences in `REGRESSION_GATE.md`, `README.md`, `OPERATIONS_RUNBOOK.md`. The only repo `H1`–`H4` IDs are R7 schema-validation/hosting docs (out of scope) | **Not fabricated.** No change. |

Also checked: the "solved retention-constant `AttributeError`" — no doc claims the
constant lives on `Database`. `docs/OPERATIONS_RUNBOOK.md` already says
`PROCESSED_UPDATES_KEEP` is in `bot/handlers.py`, which matches the code
(`bot/app.py` uses `handlers.PROCESSED_UPDATES_KEEP`). **Already correct; no edit needed.**

---

## 3. Fact-to-source map (every changed statement)

| Documented fact | Source of truth (verified) |
|---|---|
| `verify.yml` push covers `agent/**` + `openhands-workspace-*`, plus `workflow_dispatch` with required `head_sha` (string, 40-hex) | `.github/workflows/verify.yml` (YAML parsed) |
| `ci.yml` is `push`/`pull_request` on `main` only | `.github/workflows/ci.yml` (YAML parsed) |
| No per-test timeout; no `filterwarnings`/`addopts` | `pytest.ini` (3 keys only) |
| Pins: `pytest==9.0.3`, `pytest-asyncio==1.3.0`, `pyflakes==4.0.3`, `pip-audit==2.10.1`, `bandit==1.9.4`; no `pytest-timeout` | `requirements-dev.txt` |
| CI job timeouts: `ci.yml` 10/10; `verify.yml` 5 (validate) / 15 (python, frontend) | both workflow YAML files |
| No coverage gate (`pytest-cov`/`--cov-fail-under` absent) | `requirements-dev.txt`, `pytest.ini` |
| `PROCESSED_UPDATES_KEEP = 50_000` in `bot/handlers.py` | `bot/handlers.py:485`; `bot/app.py:264-265` |
| Prune is boundary-aware: `prune_processed_updates(keep, boundary)`, `boundary=None` → no-op, deletes only `update_id <= boundary`, `keep` caps only within `<= boundary` | `bot/db.py:5253-5286` (AST signature + body) |
| Poller resumes at `boundary+1` | `bot/polling.py` (`get_acknowledgment_boundary`, `boundary + 1`) |
| Boundary is monotonic and locally persisted (not Telegram ack) | `bot/db.py:5164-5248`, `bot/update_outcomes.py:93-113` |
| `update_failures` is not pruned by `prune_processed_updates` | `bot/db.py` (delete targets `processed_updates` only) |
| `sqlite3.OperationalError` is swallowed **only** for `PRAGMA incremental_vacuum` in `optimize()` | `bot/db.py:10010-10017` |
| `quick_check` `sqlite3.DatabaseError` is not swallowed; startup maintenance returns `False` | `bot/db.py:9996-10032`, `bot/app.py` startup handling |
| Shutdown stops outbox/creation/completion/refresh workers, watcher, notifier; cancels cleanup tasks; closes httpx; checkpoint; `db.close()`; checkpoint failure → WARNING | `bot/app.py:385-410` (`_post_shutdown`) |
| Prune tests exist | `tests/test_duplicate_update_dispatch.py`: `test_prune_noop_without_boundary`, `test_prune_without_keep_removes_all_at_or_below_boundary`, `test_prune_never_deletes_above_boundary`, `test_prune_keep_window_applies_only_below_boundary`, `test_prune_processed_updates_keeps_recent_window` |

A 32-check automated verification script confirmed all of the above against the
files (see §5).

---

## 4. Changes (three docs only)

`git diff --stat`:

```
 README.md                    | 10 +++++++---
 docs/OPERATIONS_RUNBOOK.md   | 52 +++++++++++++++++++++++++++++++++++++++++++-----------------------
 docs/REGRESSION_GATE.md      | 21 +++++++++++++++++++++-
```

### 4.1 `docs/REGRESSION_GATE.md` (+21 / −1)
- Intro now names **both** workflows: `ci.yml` (main only) and `verify.yml`
  (`agent/**`, `openhands-workspace-*`, manual `head_sha`).
- New section **«مهلة الاختبارات وسياسة التحذيرات (الحالة الفعلية)»**: exact
  `pytest.ini` contents, exact pins, absence of `pytest-timeout`/`pytest-cov`, CI
  job timeouts, warnings-not-errors, and an explicit **"غير مُنفَّذ محليًا"** note for
  the approved `pytest-timeout==2.4.0` / `timeout=120` / `timeout_method=signal`
  target.

### 4.2 `README.md` (+10 / −3)
- Replaced the single stale "CI runs on main" paragraph with a two-workflow
  description (`ci.yml` vs `verify.yml`).
- Added one sentence: no per-test timeout; hangs bounded only by CI job timeout;
  warnings logged but non-failing; link to the REGRESSION_GATE section.

### 4.3 `docs/OPERATIONS_RUNBOOK.md` (+52 / −23)
- §6: CI bullets now distinguish `ci.yml` vs `verify.yml` and state the timeout policy.
- §4 maintenance: `incremental_vacuum` gated on `auto_vacuum`; its
  `sqlite3.OperationalError` is swallowed in `optimize()` (not a maintenance failure);
  `quick_check` `DatabaseError` is not swallowed and blocks startup.
- §4 shutdown: exact ordered worker/task/client/checkpoint/close sequence.
- §7 retention: replaced the pre-Stage-3 "blind prune" description with the actual
  boundary-aware semantics (`boundary=None` no-op, only `<= boundary` pruned,
  unacknowledged tail always retained, `keep` caps only within the boundary).
- §7 guarantee/risk bullets: corrected the now-false "pruning re-enables re-execution"
  claim, marked the old in-memory experiment as **historical**, cited the four prune
  tests, and kept the honest residual caveat (depends on the persisted monotonic
  boundary; still not external exactly-once).
- §7 source refs: added `acknowledgment_boundary`, `get_acknowledgment_boundary`,
  `bot/update_outcomes.py`, `bot/polling.py`.

No other file was touched. No links were added that point to non-existent files.

---

## 5. Verification evidence

| Check | Command | Result |
|---|---|---|
| Fact-to-source (32 assertions) | ad-hoc Python script parsing YAML/AST/regex | **32/32 PASS** |
| Doc-path existence | extract 75 path-like refs from the 3 docs, `Path.exists()` | **0 missing** |
| Affected doc tests | `pytest -q tests/test_doc_code_parity.py tests/test_ci_workflow_security.py tests/test_verify_workflow_security.py tests/test_deploy_manifest.py` | **60 passed, 1 failed** (pre-existing env failure) |
| Full Python suite | `python -m pytest -q` | **4,450 collected → 4,449 passed, 1 failed, 77 warnings, 0 ResourceWarning** (341.65s) |
| Static | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | 0 findings |
| SAST | `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **High: 0** (Low 7, Medium 28 — pre-existing) |
| SCA | `python -m pip_audit -r requirements-dev.txt` | No known vulnerabilities found |
| Whitespace | `git diff --check` | clean |

**Baseline → final:** WP-4 baseline was 4,450 collected / 4,449 passed / 1 failed / 77
warnings. After WP-5 (docs-only): identical counts. No test added or removed.

**Pre-existing failure (unchanged, not masked):**
`tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` fails
because it forces `HOME` to a temp dir, dropping the user-site where dependencies are
installed in this sandbox (`ModuleNotFoundError: telegram`). Expected to pass in CI; not
modified or skipped.

**Docs tests:** `tests/test_doc_code_parity.py` (env/schema/poller parity),
`tests/test_ci_workflow_security.py` (bandit scope in README/RUNBOOK/REGRESSION_GATE),
and `tests/test_verify_workflow_security.py` all pass unchanged — confirming the edits
did not drift from code or from the workflow contract.

---

## 6. Preservation evidence (WP-2 / WP-4 untouched)

SHA-256 identical to the pre-WP-5 snapshot:

```
4c38bbc4bd63a1a58b8624fc4ee0948b0fde161bec2b846eb5fe75a8164efb1d  tests/test_db_thread_affinity.py
85a6167fc4a487d0d920097a1a2237c6782015ba752667010e749c9358ec4c8b  tests/test_reaper_thread_affinity.py
0265c2d85ac7ee9edd92cd3b09413161c4f422651a7b0959008ba5cba5a80f51  docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md
64f4b834c28900bdef56b92711f9d2e80ffaa886df8841d6fcd545954b11e6af  docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md
5c14a3386eb636c747a48117220d84abf5640c05fe6df93d284e5ec6ff54b554  docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-IMPLEMENTATION-REPORT-20261129.md
06460db5f1960f45a78bee596e7952ec97e2202164e5c20d2f6788937d01985b  .github/workflows/verify.yml
e4807a07e7e3e4b3a262a5a9494a6f14886740d3b547649863d6730afee5d567  tests/test_verify_workflow_security.py
```

Final SHA-256 of the edited docs: `beabcde1…` (REGRESSION_GATE), `d5d5b5d7…` (README),
`8676a2ad…` (RUNBOOK).

---

## 7. Limitations / not verified

- **The three `docs/quality/*` files were not created.** They do not exist in this tree
  or in `HEAD`; creating them would be authoring new policy with unverifiable content
  (especially `RISK-MAP.md`). Recommended as a separate, owner-approved task.
- **The `pytest-timeout==2.4.0` / 120 s / `signal` policy is not active.** It is
  documented as a non-implemented target only. Activating it requires editing
  `pytest.ini` and `requirements-dev.txt`, which is out of scope for a docs-only task.
- **H1–H4** are not referenced in the target docs; the only repo H1–H4 IDs belong to R7
  schema-validation/hosting documents. Nothing was fabricated for them.
- **CI was not run** (no push authorized). Workflow facts were verified by YAML parsing
  and the structural security tests, not by a live Actions run.
- Node/frontend tests were not run (no frontend change).
- No production/external calls, no secrets, no Telegram/OpenHands/provider access.

---

## 8. Final working-tree state

| Category | State |
|---|---|
| Staged | none |
| Unstaged (tracked) | `.github/workflows/verify.yml`, `tests/test_verify_workflow_security.py` (WP-4), `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/REGRESSION_GATE.md` (WP-5) |
| Untracked | four WP-2 files + WP-4 report + this WP-5 report |
| Deleted | none |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` (unchanged) |

No reset/clean/switch/stash, no staging, commit, push, PR, merge, deploy, release, or
Autopush. WP-1 was not started.

---

## 9. Verdict

**DONE_WITH_NOTES.**
The three existing approved docs are reconciled with the actual current tree: CI trigger
coverage now names both workflows accurately, the timeout/warning policy is documented as
what actually exists (no per-test timeout, no coverage gate), and the pruning /
`OperationalError` / shutdown documentation now matches `bot/db.py`, `bot/app.py`, and
`bot/polling.py`, backed by the four existing prune tests. All documentation and parity
tests pass; the full suite matches the prior baseline except the known environment-only
manifest failure.

Notes: three of the six named `docs/quality/*` files are absent and were deliberately not
invented; the `pytest-timeout` policy is documented as a non-implemented target; H1–H4 are
not applicable to these docs; CI was not run. Local completion is **not** publication
permission. Stop after WP-5.
