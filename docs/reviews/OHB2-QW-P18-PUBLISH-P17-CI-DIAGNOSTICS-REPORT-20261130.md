# OHB2-QW-P18 — Publish P17 CI Diagnostics Report (2026-11-30)

**Task ID:** `OHB2-QW-P18-PUBLISH-P17-CI-DIAGNOSTICS-ONLY-FILE`
**Scope:** publish the already-reviewed QW-P17 change in `.github/workflows/ci.yml` only.
**Verdict:** **PUBLISHED_TO_MAIN** — one commit, fast-forward push, remote `main` verified by API.

> This report is a local artifact. It is deliberately **not** committed or pushed (the P18
> authorization covered only `.github/workflows/ci.yml`), so it cannot contain its own commit SHA
> reference for a later commit.

---

## 1. Preflight (before any change)

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Origin | `https://github.com/TM-AEM/OpenHandBot.git` |
| Branch | `main` (upstream `origin/main`) |
| HEAD / tree | `9b6b2ffc692832abb5a7a80ddb6500f1a8cb2b5f` / `710cfd4b09b2254957d17958ba4b21e7b175a40f` |
| Working tree | 1 modified (`.github/workflows/ci.yml`), 0 staged, 0 untracked, 0 deleted, 8 ignored |
| Diff | `+15 / -1` |
| Remote `main` (API, no fetch) | `9b6b2ffc…` / tree `710cfd4b…` — equals expected parent |

## 2. Invariants re-verified before commit

| Check | Result |
|---|---|
| Ratchet script byte-identical | YES — 3380 bytes, `sha256 3dbc23285977b1ac…` |
| Baseline markers | unchanged — `3.13 14237/15980`, `3.11 14226/15980` |
| Python 3.13 pytest command | token-identical to the previous command |
| Python 3.11 pytest command | previous command + exactly one flag (`--cov-report=term-missing`) |
| Matrix / `permissions` / `concurrency` | unchanged |
| Jobs | unchanged (`test`, `frontend`) |
| Artifact action | `actions/upload-artifact@v4` already used in the repo (`f02-review.yml:330`) |

## 3. Commit

| Item | Value |
|---|---|
| Commit | `738f167c2f1eac047816e6aaa68f172b7167f61f` |
| Parent | `9b6b2ffc692832abb5a7a80ddb6500f1a8cb2b5f` |
| Message | `ci: add Python 3.11 coverage diagnostics` |
| Files | exactly 1 — `.github/workflows/ci.yml` (`+15 / -1`) |
| Staged-set guard | passed (`staged=[.github/workflows/ci.yml]`) |

## 4. Push

| Item | Value |
|---|---|
| Command | `git push origin HEAD:refs/heads/main` (fast-forward only) |
| Result | `9b6b2ff..738f167  HEAD -> main` — exit 0 |
| Force / rebase / branch / PR | none |
| Remote check before push | `9b6b2ffc…` (expected parent) — verified via API |

## 5. Post-push verification (GitHub API, authoritative)

| Item | Value |
|---|---|
| Remote `main` commit | `738f167c2f1eac047816e6aaa68f172b7167f61f` |
| Remote `main` tree | `50375fcaeadd6b05b5561b7881baed933359007d` |
| Local `HEAD` / tree | identical (`738f167c…` / `50375fca…`) |
| Commit message on remote | `ci: add Python 3.11 coverage diagnostics` |

## 6. CI

**Status: `CI_PENDING`** — run `46346818540` (`CI`, `main`, `738f167`) was created automatically by
the push and was still `in_progress` when this report was written. No manual dispatch, rerun or
cancellation was performed. Push success is **not** evidence of CI success.

## 7. Preserved state

- 8 ignored items unchanged (`.coverage`, `.pytest_cache/`, six `__pycache__/` directories).
- No source, test, dependency, baseline, docs or other workflow file was modified by the commit.
- No baseline reduction, no threshold change, no version pinning.
- This report is the only untracked addition after the push, and it is not part of any commit.

## 8. Out of scope (not done)

Notion was not updated; Mini App / frontend untouched; no release, deploy, merge, PR or branch
creation; no workflow manipulation beyond the natural push trigger.
