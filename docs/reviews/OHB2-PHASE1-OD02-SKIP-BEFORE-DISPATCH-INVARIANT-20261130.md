# OHB2-PHASE1-OD02-SKIP-BEFORE-DISPATCH-INVARIANT (2026-11-30)

**Verdict:** `DONE` (محلي، بلا نشر) — الثابت الناقص الوحيد في OD-02 Option B مُنفَّذ بأقل تغيير ممكن.
`E3`+`E4` فقط · `E5`=0 · `E6`=0 · `E7`=0 · `E8`=0.

---

## 1. خط الأساس والحالة النهائية

| البند | baseline | final |
|---|---|---|
| Branch / HEAD / tree | `main` / `1296e153…` / `04f793b7…` | **كما هو** |
| upstream | `origin/main` = `1296e15` | كما هو (لا نشر) |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / deleted / ignored | 0 / 0 / 9 | 0 / 0 / 9 |
| modified / untracked | 29 / 27 | **30 / 27** |
| `git diff --shortstat` | `1840+/115-` | `1865+/115-` |
| `.coverage` sha256 | `7fc8c08d…f855977a` | **نفسه** |
| `.pytest_cache` mtime | `1795966070` | **نفسه** |

**الحفظ:** `diff` بين بيانَي `git status --porcelain` = **سطر واحد** جديد: ` M bot/polling.py`.
`tests/test_f01_operator_recovery.py` و`docs/OPERATIONS_RUNBOOK.md` كانا معدَّلين أصلًا (بلا سطر جديد).

---

## 2. تتبّع دورة الحياة (Phase 0)

| العنصر | الدليل |
|---|---|
| اختيار المعرّف | `getattr(update, "update_id", None)` — نفس ما يستخدمه `collect_outcomes` (`bot/polling.py:196-206`) |
| قراءة القاعدة | `db.update_outcome(uid)` — المالك الوحيد `Database`، نفس الكائن المستخدم في `collect_outcomes` و`commit_batch_outcomes` |
| قيمة التخطّي القياسية | `bot/update_outcomes.py:37` `OPERATOR_SKIPPED = "operator_skipped"`، ضمن `_ACK_ELIGIBLE` (`:55`) |
| كاتبها الوحيد | `bot/db.py:5246 record_operator_skip` (يكتب `processed_updates.outcome` + `update_resolutions` في معاملة واحدة) |
| التوزيع | `dispatch_and_wait` (`bot/polling.py:189`) |
| جامع النتائج | `collect_outcomes` (`:196`) — يقرأ `db.update_outcome`، `None ⇒ partial_or_unknown` |
| التقدّم | `commit_batch_outcomes` + `advance_offset` (`:173-183`) |
| إعادة المحاولة القائمة | الفشل لا يُسجَّل في `processed_updates` ⇒ إعادة تسليم + تنفيذ (مُغطّى بـ`test_permanent_failure_retries_and_blocks`) |

**تأكيد الغياب قبل التنفيذ:** `grep OPERATOR_SKIPPED bot/polling.py` ⇒ **صفر** (الفحص لم يكن موجودًا).

---

## 3. التنفيذ

```python
for update in updates:
    update_id = getattr(update, "update_id", None)
    if self._is_operator_skipped(update_id):
        log.info("تخطّي إرسال تحديث محسوم بتخطّي مشغّل (%s) — النتيجة محفوظة، الحدّ هيتقدّم.", update_id)
        continue
    await self.dispatch_and_wait(update)
```

`_is_operator_skipped(update_id)` ⇒ `isinstance(update_id, int) and db.update_outcome(update_id) == update_outcomes.OPERATOR_SKIPPED`.

- **قبل التوزيع مباشرة**، بلا تغيير في ترتيب الدفعة، ولا في ملكية القاعدة، ولا في حدود المعاملات، ولا في دلالات `commit_batch_outcomes`/الـ offset.
- **أي فئة أخرى** ⇒ `False` ⇒ نفس السلوك القديم حرفيًّا.
- **سباق متبقٍّ موثَّق:** تخطّي يُسجَّل بعد القراءة (نفس الدفعة) ⇒ توزيع واحد في الدورة الحالية؛ الحماية من الدورة التالية. لا ادعاء حماية داخل الدفعة.
- **تشخيص:** `log.info` بنفس أسلوب الـ poller (تحذير الحدّ غير المتقدّم مستخدم للحجب فقط).

**لم يُغيَّر:** `record_operator_skip` · قواعد الأهلية · `collect_outcomes` · `commit_batch_outcomes` · دلالات retry · أي أمر/route/جدول/فهرس/هجرة/`callback_refs`.

---

## 4. الاختبارات (4 جديدة)

| Node ID | يثبت |
|---|---|
| `tests/test_f01_operator_recovery.py::test_operator_skipped_update_is_not_dispatched` | `app.calls == 0` · الحدّ = 11 · النتيجة `operator_skipped` |
| `…::test_unskipped_failure_is_still_dispatched` | `failed_permanent` ⇒ `app.calls == 1` · الحدّ `None` (retry محفوظ) |
| `…::test_rejected_ineligible_is_still_dispatched` | `rejected_ineligible` ⇒ يتوزّع (`app.calls == 1`) |
| `…::test_mixed_batch_skips_only_the_resolved_update` | دفعة `[11,12]` ⇒ يتوزّع 12 فقط · الحدّ = 12 |

---

## 5. التحقق

| الأمر | النتيجة |
|---|---|
| الاختيار الآمن غير Mini App (20 `--ignore`) | **4256 passed · 0 failed · 0 skipped · 0 errors · 0 warnings · exit 0 · 309.39s** |
| اتصالات خارجية (netwatch) | **0** |
| `pyflakes bot/ automation/ tools/ main.py tests/` | exit **0** |
| `tools/check_quality_gates.py` | **G1–G7 PASS** · `quality gates: OK` |
| `git diff --check` | نظيف |

**ملاحظة عيب قائم (سابق للوجود):** تشغيل `tests/test_f01_operator_recovery.py` **منفردًا** يُظهر فشلًا واحدًا
`PytestUnraisableExceptionWarning` (event loop غير مُغلق يُجمَع في اختبار لاحق). الدليل على أنه ليس من هذا التغيير:
مع استثناء الاختبارات الأربعة الجديدة (`-k "not …"`) يستمر الفشل لكن على **اختبار آخر** (`test_updates_skip_bad_syntax[args2]`).
الحزمة الكاملة (البوابة الفعلية) خضراء: 4256 passed.

---

## 6. الملفات

| المسار | نوع | السبب |
|---|---|---|
| `bot/polling.py` | تعديل | فحص `operator_skipped` قبل التوزيع + helper موثَّق |
| `tests/test_f01_operator_recovery.py` | تعديل (ملف معدَّل أصلًا) | 4 اختبارات |
| `docs/OPERATIONS_RUNBOOK.md` | تعديل (ملف معدَّل أصلًا) | جملة واحدة في صف `/updates_skip` |
| `.agent/PROGRESS.md` | append-only | بلوك المهمة |
| هذا التقرير | جديد | — |

---

## 7. المتبقّي (بلا تغيير)

`O-7`/`callback_refs` (نشر WP-07) · R7 `D-04` (قيمة TTL + تعريف الإبطال) · WP-01 قبول + مراجعة مستقلة · `PR #7` · `OD-05` · `DEF-011` PARTIAL · `WP-03/D-05`/`FIND-02`.

## 8. تأكيدات

لا staging/commit/push/fetch/branch/PR/merge/deploy/release · لا CI/GitHub/API/شبكة · لا تثبيت/تغيير بيئة · Mini App لم يُلمَس (ولا الثلاثة المرخَّصة) · لا مراجعة مستقلة ولا Phase 2 · `F-04` يخصّ `1296e15` فقط.
