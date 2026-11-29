# OHB2-QW-P6 — Isolated Python 3.13 Dynamic Validation Report (2026-11-29)

**Task ID:** `OHB2-QW-P6-ISOLATED-PYTHON313-DYNAMIC-VALIDATION`
**Authorization:** owner-approved QW-P5 isolated route (temporary venv outside the repo, pinned
dev requirements from official PyPI, local/offline validation).
**Verdict:** **VALIDATED_WITH_NOTES**
**Python 3.11: NOT VALIDATED** (not installed; not authorized to provision).

> This verdict is a validation result only. It is **not** authorization to commit, push, open a
> PR, merge, deploy, release, or run CI. Nothing was published.

---

## 1. Preflight

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream | none configured |
| Remotes | `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Staged / deleted / renamed | 0 / 0 / 0 |
| Modified tracked | 14 |
| Untracked | 15 |
| Diff | `14 files changed, 296 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 |
| Ignored artifacts | `.coverage` (mtime 16:48), `.pytest_cache/` (15:27), `__pycache__/` trees — all **pre-date** this task and were not modified |
| Target report | absent before creation |

**Comparison with the P5 baseline:** identical (14 modified, 15 untracked, 0 staged, same diffstat,
same HEAD/tree). **No unexpected drift.**

**Requirements audit** (no install performed before this audit):

- `requirements-dev.txt`: `-r requirements.txt` (single local include), then exact pins
  `pytest==9.0.3`, `pytest-asyncio==1.3.0`, `pytest-cov==7.1.0`, `pyflakes==4.0.3`,
  `pip-audit==2.10.1`, `bandit==1.9.4`.
- `requirements.txt`: `python-telegram-bot[all]==22.8`, `httpx==0.28.1`, `python-dotenv==1.2.4`,
  `starlette==1.3.1`, `uvicorn==0.34.0`, `anyio==4.16.0`.
- No `--index-url`/`--extra-index-url`, no `git+`, no `-e`, no local paths, no credentials.
- The project itself is **not** installed (no `pip install .`, no `-e .`).
- Interpreter: `/usr/local/bin/python3.13` → **3.13.15**, exactly the baseline interpreter.

Gate passed → proceeded.

---

## 2. Isolated setup (outside the repository)

```
/usr/local/bin/python3.13 -m venv /tmp/qw-p6/venv
PIP_CACHE_DIR=/tmp/qw-p6/pipcache PIP_DISABLE_PIP_VERSION_CHECK=1 \
  /tmp/qw-p6/venv/bin/python -m pip install --only-binary=:all: --no-input -r requirements-dev.txt
```

- Venv interpreter: `3.13.15` (`/tmp/qw-p6/venv/bin/python`).
- pip was **not** upgraded (venv-bundled `pip 26.2.2`); no `setuptools`/`wheel` changes.
- `--only-binary=:all:` ⇒ **wheels only, no source builds**.
- Install exit code **0**; log kept at `/tmp/qw-p6/pip-install.log`.
- `pip check` → `No broken requirements found.` (exit 0).

Resolved versions (direct, all matching the pins): `pytest 9.0.3`, `pytest-asyncio 1.3.0`,
`pytest-cov 7.1.0`, `coverage 7.17.5`, `pyflakes 4.0.3`, `pip-audit 2.10.1`, `bandit 1.9.4`,
`python-telegram-bot 22.8`, `httpx 0.28.1`, `anyio 4.16.0`, `starlette 1.3.1`, `uvicorn 0.34.0`,
`python-dotenv 1.2.4`.

Transitive (unpinned by the repo, resolved by the index): `apscheduler 3.11.3`, `tornado 6.6.1`,
`cachetools 7.3.4`, `aiolimiter 1.2.1`, `PyYAML 6.0.4`, `requests 2.34.2`, `cryptography 50.0.2`,
`certifi 2026.11.20`, `rich 15.0.0`, `stevedore 5.10.0`, `cyclonedx-python-lib 11.13.0`, etc.
The four versions recorded in the baseline document (`pytest`, `pytest-asyncio`, `pytest-cov`,
`coverage`) reproduce **exactly**.

---

## 3. Validation results (fresh evidence, Python 3.13.15)

All runs used `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, `COVERAGE_FILE=/tmp/qw-p6/.coverage`
and JSON output under `/tmp/qw-p6/`.

### 3.1 Smoke collection — RESOLVED

```
pytest -m smoke --collect-only -q -p no:cacheprovider
→ 6/4479 tests collected (4473 deselected) in 1.22s
```

Exactly the six expected node IDs (the guard `EXPECTED` set, which the guard test re-asserted and
passed).

### 3.2 Smoke execution — RESOLVED

```
pytest -m smoke -q -p no:cacheprovider
→ 6 passed, 4473 deselected, 4 warnings in 1.57s
```

### 3.3 Focused QW tests — RESOLVED

```
pytest -q tests/test_coverage_ratchet.py tests/test_smoke_marker.py \
         tests/test_db_thread_affinity.py tests/test_reaper_thread_affinity.py \
         tests/test_ci_workflow_security.py tests/test_verify_workflow_security.py \
         tests/test_doc_code_parity.py
→ 105 passed in 5.87s
```

Covers coverage-ratchet, smoke-marker, thread-affinity (static + behavioural), CI-security,
verify-workflow security and doc/code parity.

### 3.4 Full suite + coverage — RESOLVED

```
env -u GITHUB_TOKEN -u OPENHANDS_API_KEY -u TELEGRAM_BOT_TOKEN -u PROXY_KEY \
    HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 ALL_PROXY=http://127.0.0.1:9 \
    NO_PROXY=127.0.0.1,localhost,::1 PYTHONDONTWRITEBYTECODE=1 COVERAGE_FILE=/tmp/qw-p6/.coverage \
    pytest -q -p no:cacheprovider --cov=bot --cov=main --cov-report=term \
           --cov-report=json:/tmp/qw-p6/coverage.json
→ 4479 passed, 0 failed, 0 skipped, 2579 warnings in 376.46s   (exit 0)
```

| Metric | Value |
|---|---|
| Passed / failed / skipped | **4479 / 0 / 0** |
| Duration | 376.46 s |
| `covered_lines` | **14237** |
| `num_statements` | **15980** |
| `missing_lines` | 1743 |
| `excluded_lines` | **15** (matches the baseline document's recorded 15) |
| Percentage | **89.0926 %** |
| Baseline marker (`3.13`) | 14237 / 15980 → **identical** |

**Comparability fingerprint:** scope `--cov=bot --cov=main` (same as both workflows and the
baseline document); no `.coveragerc`/`setup.cfg`/`pyproject.toml`/`tox.ini` ⇒ coverage.py default
exclusions only; 52 measured files (`bot/**/*.py` + `main.py`, incl. 9 `bot/web` modules), tree
fingerprint `389b581fa1bc896d256748df1bb5e02a36740f198797557dbc9ecfe244cd8f20`; Python 3.13.15;
coverage.py 7.17.5; pytest 9.0.3. **Scope and semantics match the baseline ⇒ comparable.**

**Real gate execution against the fresh JSON** (shipped snippet, real repo baseline):

```
coverage-ratchet: python=3.13 baseline=14237/15980 (8909 bp) current=14237/15980 (8909 bp)
coverage-ratchet: PASS (non-decreasing)
exit: 0
```

### 3.5 A failed first attempt — diagnosed, not a code failure

The **first** full-suite run used `NO_PROXY=` (empty) together with the dead-port proxies. httpx
then routed **loopback** traffic through the dead proxy, and 25 real-local-HTTP tests failed
(`test_real_http_file_download`, `test_real_http_miniapp_download`,
`test_repair_plan_01_*`): `25 failed, 4454 passed`.

Re-running exactly those files with `NO_PROXY=127.0.0.1,localhost,::1` gave **103 passed**
(17.25 s), and the authoritative full re-run above gave **4479 passed / 0 failed**. The failures
were an artifact of my own defensive proxy configuration, not of the repository. Both runs are
reported for transparency; only the second is the validation result.

---

## 4. Offline / safety measures actually applied

- **No credentials:** `GITHUB_TOKEN`, `OPENHANDS_API_KEY`, `TELEGRAM_BOT_TOKEN`, `PROXY_KEY`
  unset for the runs.
- **Outbound HTTP blocked:** `HTTP(S)_PROXY`/`ALL_PROXY` pointed at a closed local port
  (`127.0.0.1:9`), with loopback exempted so local test servers keep working. Any accidental
  outbound request would fail fast.
- **Network namespaces unavailable:** `unshare -rn` is denied in this container
  (`write failed /proc/self/uid_map: Operation not permitted`), and `ip` is absent, so true
  netns isolation could not be used. This is a limitation, mitigated as above.
- **Inspection before the full run:** test HTTP goes through `httpx.MockTransport` or fake
  clients; hostnames are `.test`/`.invalid`; the only real sockets bind `127.0.0.1`
  (`tests/_real_http.py`, `tests/test_miniapp_integration.py`).
- **No repository artifacts:** `-p no:cacheprovider`, `PYTHONDONTWRITEBYTECODE=1`, coverage file
  and JSON under `/tmp/qw-p6/`. Post-run `git status` is unchanged (§6) and the ignored
  `.coverage`/`.pytest_cache` mtimes are untouched.
- **No frontend/Mini App work**, no application DB, no provider calls, no CI dispatch.

---

## 5. Observation that needs owner awareness: warning count

Fresh run: **2579 warnings**, of which **≈2509 are `ResourceWarning: unclosed database in
<sqlite3.Connection …>`**, emitted at `bot/db.py` call sites (e.g. lines 1951, 2007, 2022, 2027,
2100, 2155, 2165, 2196) and surfaced wherever GC happens (`ast.py:50`,
`asyncio/base_events.py:431`). The remaining ≈70 are third-party deprecations
(starlette `httpx2`, anyio `BlockingPortal`, PTB `retry_after`).

Historical reports state "0 ResourceWarning / 77 warnings". **This run does not reproduce that
figure**, and the difference cannot be explained from the current tree: HEAD is unchanged, no
`bot/` file differs, and `tests/conftest.py` contains no global DB cleanup. The likely cause is
measurement conditions (warning filters or interpreter behaviour), not a code change — but that is
an inference, not a verified fact. It does **not** affect pass/fail (0 failures) or coverage
(exact match), and the gate passes. Flagged for the owner; not investigated further here because
it is outside this task's scope and would require code/test changes that are not authorized.

---

## 6. Final Git state (proof that only the report was added)

| Item | Preflight | Final |
|---|---|---|
| Modified tracked | 14 | **14** |
| Untracked | 15 | **16** (only this report added) |
| Staged | 0 | **0** |
| Deleted | 0 | **0** |
| Diffstat | 296+/33− | **296+/33−** |
| HEAD / tree | `dbe95e1…` / `4260d54…` | **unchanged** |
| `.coverage` mtime | 16:48 | **16:48** (untouched) |
| `.pytest_cache` mtime | 15:27 | **15:27** (untouched) |

No repository file was edited, added (other than this report), removed, or reformatted. The venv,
pip cache, logs, coverage data and gate script remain under `/tmp/qw-p6/` and were not deleted.

---

## 7. Resolved vs unresolved

| QW-P4/P5 blocked item | Status now | Evidence |
|---|---|---|
| Focused QW pytest | **RESOLVED** | 105 passed |
| Smoke collection (3.13) | **RESOLVED** | 6/4479 collected |
| Smoke execution (3.13) | **RESOLVED** | 6 passed |
| Full Python suite (3.13) | **RESOLVED** | 4479 passed, 0 failed, 0 skipped |
| Comparable coverage measurement | **RESOLVED** | 14237/15980 = 89.0926 %, identical to baseline |
| Gate fail-closed with real data | **RESOLVED** | PASS, exit 0 (8909 bp both sides) |
| Python 3.11 validation | **NOT VALIDATED** | interpreter not installed; provisioning not authorized |

---

## 8. Limitations

- **Python 3.11 not validated.** The 3.11 baseline row (14226/15980) is untouched and unverified.
- **3.13 patch drift** remains possible in CI: the baseline was measured on 3.13.15, and CI's
  `3.13` selector resolves the latest patch (the local uv index lists 3.13.18). If CI reports
  different totals, re-measure and **raise** the marker; never lower it.
- **Transitive versions are not pinned by the repo**, so a future reinstall may resolve
  differently.
- **No network-namespace isolation** (blocked by the runtime); mitigated by dead-port proxies,
  loopback exemption and credential removal.
- **Frontend/Mini App** tests were not run (out of scope).
- Warning-count discrepancy (§5) is unexplained.

---

## 9. Remaining owner decision

The 3.13 validation gap is closed; the smallest remaining decision is **whether to authorize the
publication step** (commit the 27/28-path QW set and push so `verify.yml` runs on 3.11 **and**
3.13), and — separately — whether to resolve the `ResourceWarning` discrepancy before publishing.
Until then, nothing is published.

---

## 10. Report creation status

`docs/reviews/OHB2-QW-P6-ISOLATED-PYTHON313-DYNAMIC-VALIDATION-REPORT-20261129.md` did not exist
at preflight and was created without overwriting. It is the **only** file added to the repository
by this task.
