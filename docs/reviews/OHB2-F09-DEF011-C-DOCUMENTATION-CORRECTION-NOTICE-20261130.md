# OHB2-F09 — DEF-011-C Documentation Correction Notice (2026-11-30)

**Task ID:** `OHB2-F09-DEF011-C-DOCUMENTATION-CORRECTION-NOTICE`
**Mode:** documentation/provenance investigation (no code, test, config, workflow or dependency change)
**Verdict:** **`BLOCKED`** — the requested mapping does not hold, and no correction is outstanding
**Notice created:** **none** (see §5)

> This report claims neither code, test, CI, review, owner acceptance nor publication evidence.
> `DEF-011` was not closed. No independent review was started.

---

## 1. Baseline Git state

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 20 / 12 |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` |

All pre-existing modifications, untracked reports, ignored files and `.openhands/` were
preserved; nothing was staged, committed or reset.

---

## 2. Evidence timeline (source of truth)

| Date | Task ID | Artefact | What it says | Class |
|---|---|---|---|---|
| 2026-11-19 | `OHB2-WP07-BATCH04-DEF011-F01-…` | `docs/reviews/OHB2-WP07-BATCH04-DEF011-F01-IMPLEMENTATION-REPORT.md` §9 | Historical row: `DEF-011-C — OPEN / NOT IMPLEMENTED` | historical claim |
| 2026-11-21 | same | same file, `LATER CORRECTION` #1 | F-03 doc remediation done; **but** the notice itself still says A **and C** remain NOT IMPLEMENTED | historical claim (superseded) |
| 2026-11-21/22 | `OHB2-WP07-DEF011-F03-…` | `docs/audits/OHB2-WP07-DEF011-F03-IMPLEMENTATION-REPORT.md` | Correction notices for the proposal and batch reports | documentation |
| 2026-11-22 | same | `docs/audits/OHB2-WP07-CONDITIONAL-OWNER-ACCEPTANCE-PROPOSAL.md:39` | **`DEF-011-C` … IMPLEMENTED (2026-11-22)**; emitted only after local `STORED` | documentation |
| 2026-11-22 | same | `docs/reviews/OHB2-WP07-FINAL-STABILIZATION-BATCH-REPORT.md:218` | **C now implemented**; six `to_thread` occurrences | documentation |
| 2026-11-22 | same | `docs/audits/OHB2-WP07-DEF011-F03-IMPLEMENTATION-REPORT.md:277-284` | `LATER CORRECTION — 2026-11-22`: `to_thread` count is **six**, not five | documentation |
| 2026-11-24 | `OHB2-DEF011-F03-INDEPENDENT-REVIEW` | `docs/reviews/OHB2-DEF011-F03-INDEPENDENT-REVIEW-REPORT.md:276-277` | **F-03** = notices say C not implemented while code implements it; **F-09** = report says five `to_thread`, code has six | review finding |
| 2026-11-24 | `OHB2-DEF011-REMAINING-SCOPE-AND-READINESS-AUDIT` | `…AUDIT-REPORT-20261124.md:178-192` | `DEF-011-F03-FOLLOW-01`: the **2026-11-21 notice** still says C not implemented; disposition `OPEN` at that time | audit |
| 2026-11-24 | `OHB2-DEF011-F03-STALE-C-CORRECTION` | `docs/reviews/OHB2-DEF011-F03-STALE-C-CORRECTION-REPORT-20261124.md` + BATCH04 `LATER CORRECTION` #2 (`:318-330`) | The 2026-11-21 C statement is **STALE**; **C is IMPLEMENTED** (local-only copy); **A remains NOT IMPLEMENTED**; **DEF-011 remains OPEN** | implementation + local verification |
| 2026-11-24 | `OHB2-DEF011-REMAINING-SCOPE-NEXT-TASK-AUDIT` | `…NEXT-TASK-AUDIT-REPORT-20261124.md:104` | `F-09` — **RESOLVED — documentation correction** (six `to_thread`) | audit |
| 2026-11-27 | `OHB2-POST-PUBLICATION-AUDIT-REMEDIATION` | `.agent/PROGRESS.md:5213` | "F-03/F-09: proposal/batch notices and the F-03 implementation report now record `DEF-011-C` as IMPLEMENTED …" — one sentence covering **both** findings | progress record |

### 2.1 Implementation evidence (independent of any summary)

| Evidence | Location (verified 2026-11-30) |
|---|---|
| Local-only acceptance copy constant | `bot/handlers.py:2562` `ATTACHMENT_ACCEPTED_TEXT` (comment at `:2561` states it is emitted only on `AcceptOutcome.STORED`) |
| Emitted only after local storage | `bot/handlers.py:3000-3001` `if result.outcome is AcceptOutcome.STORED: reply = ATTACHMENT_ACCEPTED_TEXT` |
| `to_thread` occurrences in attachments | `grep -c "to_thread" bot/attachments.py` → **6** (`:90` import, `:560`, `:957` docstring, `:1010`, `:1025`, `:1402`) |

This is source inspection (`E0`). No test run was performed for this task.

---

## 3. Mapping analysis — does F-09 map to the DEF-011-C discrepancy?

**No. The mapping is refuted by the primary sources.**

| Finding | Definition (verbatim, `OHB2-DEF011-F03-INDEPENDENT-REVIEW-REPORT.md`) | Subject |
|---|---|---|
| **F-03** | "F-03 notices and the implementation report still say `DEF-011-C` is NOT IMPLEMENTED, while current `bot/handlers.py` contains the `DEF-011-C` local-only acceptance copy and tests." (line 276) | **DEF-011-C status** |
| **F-09** | "The F-03 implementation report says five `to_thread` occurrences and T-4 says 'five'; current code and notices say six." (line 277) | **`to_thread` count** |

Corroborating: `OHB2-DEF011-REMAINING-SCOPE-NEXT-TASK-AUDIT-REPORT-20261124.md:104` labels
F-09 "RESOLVED — documentation correction … six `to_thread` occurrences"; nothing in that
row mentions `DEF-011-C`.

The only place where the two identifiers appear in the same sentence is
`.agent/PROGRESS.md:5213` ("F-03/F-09: proposal/batch notices … now record `DEF-011-C` as
IMPLEMENTED"). That is a **summary sentence in a progress log**, not a finding definition.
It is the most likely origin of the mislabelling, and per the no-rewrite rule it was left
unchanged.

**Conclusion:** the DEF-011-C documentation discrepancy is **F-03**, not F-09.

---

## 4. Is any correction still outstanding?

| Item | Current canonical state | Outstanding? |
|---|---|---|
| `DEF-011-C` marked NOT IMPLEMENTED | Superseded twice: `BATCH04 … REPORT.md:318-330` (`LATER CORRECTION — 2026-11-24`) and the proposal/batch notices (`:39`, `:218`) all record **IMPLEMENTED (local-only copy)** | **No** |
| Historical rows still saying C not implemented | Preserved deliberately as historical record; each is covered by an append-only dated notice | **No** (by design) |
| `to_thread` five vs six (F-09) | `docs/audits/OHB2-WP07-DEF011-F03-IMPLEMENTATION-REPORT.md:277-284` records **six**; code has **6** | **No** |
| `DEF-011-A` (quota ledger) | Still **NOT IMPLEMENTED**; blocked by `D-12` / `OD-04` | Open, by design |
| `DEF-011` overall | **OPEN** | Open, by design |

Correction-notice counts (`grep -c "LATER CORRECTION"`): proposal `1`, final-stabilization
`1`, BATCH04 `2`, F-03 implementation report `5`.

---

## 5. Why no correction notice was created

1. The task's stated mapping (F-09 → DEF-011-C) is false (§3). A notice filed under that
   label would mislabel a `to_thread`-count finding as a C-status finding — a new
   documentation defect rather than a fix.
2. The DEF-011-C discrepancy is already corrected by a dated, append-only notice
   (`2026-11-24`, BATCH04 `:318-330`) plus two supporting notices. Adding another would
   duplicate it, which the task explicitly forbids ("avoid … duplicate notices").
3. The task's own Phase-0 rule applies: *"If not established, stop BLOCKED; do not guess."*

**No file other than this report was created or modified.**

---

## 6. What would unblock this task

| # | Required evidence / decision |
|---|---|
| 1 | Owner clarification that the intended item is the **`to_thread` count (F-09)** — already corrected, so the task would be a no-op — or a different, currently stale claim that can be named with `file:line`. |
| 2 | Or a demonstration that some **current canonical** document still asserts `DEF-011-C` NOT IMPLEMENTED without an adjacent superseding notice. None was found: the only such text is inside preserved historical notices already superseded. |
| 3 | If a new stale copy is found, the same rules apply: one dated append-only notice, no rewrite of history. |

---

## 7. Validation performed

| Check | Command | Result |
|---|---|---|
| Finding definitions | `sed -n '270,283p' docs/reviews/OHB2-DEF011-F03-INDEPENDENT-REVIEW-REPORT.md` | F-03 = C status; F-09 = `to_thread` count |
| F-09 disposition | `grep -n "F-09" docs/reviews/OHB2-DEF011-REMAINING-SCOPE-NEXT-TASK-AUDIT-REPORT-20261124.md` | `RESOLVED — documentation correction` |
| C correction present | `sed -n '300,335p' docs/reviews/OHB2-WP07-BATCH04-DEF011-F01-IMPLEMENTATION-REPORT.md` | `LATER CORRECTION — 2026-11-24`, C IMPLEMENTED, A NOT IMPLEMENTED, DEF-011 OPEN |
| Code evidence | `grep -n "ATTACHMENT_ACCEPTED_TEXT\|AcceptOutcome.STORED" bot/handlers.py` | `:2562`, `:3000-3001` |
| `to_thread` count | `grep -c "to_thread" bot/attachments.py` | `6` |
| Notice inventory | `grep -c "LATER CORRECTION"` on four files | 1 / 1 / 2 / 5 |

No pytest, no installation, no environment change, no network, no CI, no Git mutation.

---

## 8. Changed-file manifest

| Path | Type |
|---|---|
| `docs/reviews/OHB2-F09-DEF011-C-DOCUMENTATION-CORRECTION-NOTICE-20261130.md` | new (this report only) |

---

## 9. Final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified / untracked | 20 / 12 | 20 / 13 (this report) |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` | unchanged |

---

## 10. Verdict

**`BLOCKED`.** The requested notice cannot be written accurately:

- F-09 is the `to_thread` count (5 → 6), **not** the `DEF-011-C` status.
- The `DEF-011-C` discrepancy (finding F-03) is already corrected by a dated append-only
  notice dated 2026-11-24.
- `DEF-011-A` remains **NOT IMPLEMENTED**, `DEF-011` remains **OPEN**, and neither was
  changed here.

**Next eligible action:** owner confirmation of which item is intended. If it is the
already-corrected F-09 count, the item should be closed as "no action required"; if it is a
different stale claim, it must be supplied with `file:line`.
