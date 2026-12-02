# OHB2-F01-L2 — تقرير تنفيذ استرجاع المشغّل لصفوف قديمة بلا نتيجة

| البند | القيمة |
|---|---|
| Task ID | `OHB2-F01-L2-LEGACY-NULL-OUTCOME-OPERATOR-RECOVERY-IMPLEMENTATION` |
| **الحكم** | **`IMPLEMENTED_LOCAL / NOT_PUBLISHED` — `VERIFICATION_PARTIAL`** |
| سبب التحفّظ | الكود مكتمل ومُتحقَّق على طبقة القاعدة بالتنفيذ (32/32). **مجموعة pytest لم تُشغَّل**: البيئة أُعيد ضبطها (مفيش pytest/PTB/httpx)، وتثبيت الحزم **ممنوع** صراحةً في هذه المهمة. |

---

## 1) حالة Git

| البند | قبل (baseline) | بعد |
|---|---|---|
| repo | `/workspace/project/OpenHandBot` | نفسه |
| branch | `main` | `main` |
| HEAD | `1296e15399d077aa355b0a23ad87a263c847996a` | **نفسه** |
| Tree | `04f793b76f12284f75e2296429955074d1fed440` | **نفسه** |
| `HEAD@{0}` | `1296e153…` | **نفسه** |
| Refs / backup | 19 / 3 | 19 / 3 |
| modified | 9 | **9** (نفس الملفات) |
| staged | 0 | **0** |
| untracked | 1 | **3** (+`tests/test_f01_l2_legacy_null_recovery.py` + هذا التقرير) |
| deleted | 0 | **0** |
| ignored | 8 | 8 |
| `diff --shortstat` | `594 insertions(+), 13 deletions(-)` | `1065 insertions(+), 17 deletions(-)` |

**حفظ الحالة السابقة:** نفس الملفات التسعة المعدّلة قبل المهمة لم تتغيّر إلا حيث لزم
(`bot/db.py`, `bot/handlers.py`, `bot/app.py`, `bot/update_outcomes.py`,
`docs/OPERATIONS_RUNBOOK.md`, `docs/proposals/…ADR.md`, `.agent/PROGRESS.md`).
`tests/test_def011_a_option_b_limits.py` و`tests/test_def011_fs_offload.py` و
`tests/test_f01_operator_recovery.py` **ما اتلمسوش**.

---

## 2) الملفات والتغييرات

| الملف | التغيير | السبب |
|---|---|---|
| `bot/update_outcomes.py:42-46` | `LEGACY_NULL = "legacy_null"` + إضافته لـ`_INELIGIBLE` | فئة غير مؤهّلة صريحة (fail-closed) |
| `bot/db.py:5200` | `LEGACY_SKIP_OK` / `LEGACY_SKIP_NOT_LEGACY` | رموز نتيجة حتمية |
| `bot/db.py:5288` | `_legacy_resolution_in_txn` | هل الصف NULL وعليه قرار؟ |
| `bot/db.py:5306` | `_legacy_outcome_in_txn` | `operator_skipped` أو `legacy_null` |
| `bot/db.py:5314` | `record_legacy_null_resolution` | القرار الذرّي (D1/D2/D3) |
| `bot/db.py:5381/5405` | `list_legacy_null_rows` / `count_legacy_null_rows` | عرض محدود (D4) |
| `bot/db.py:5417` | `_classify_legacy_null_failures_nocommit` | تصنيف D5 |
| `bot/db.py:5445` | `log_legacy_null_summary` | تحذير البدء (D6) |
| `bot/db.py` (`_outcome_in_txn`, `update_outcome`) | fallback مدرك للقرار | تقدّم الحدّ **بلا** كتابة على العمود |
| `bot/db.py` (`commit_batch_outcomes`) | تخطّي الـupsert للصف القديم المحسوم | منع محو NULL |
| `bot/db.py` (`_init_schema`) | استدعاء التصنيف | D5 عند الفتح |
| `bot/handlers.py:4161/4172` | usage + محلّل `confirm-legacy` | D2 |
| `bot/handlers.py:4199+` | قسم legacy في `_updates_status_text` | D4 |
| `bot/handlers.py:4338` | `updates_skip_legacy` | D1/D2/D3 |
| `bot/handlers.py` HELP_TEXT | سطرين للأمر الجديد | اتساق |
| `bot/app.py:76/171` | تسجيل الأمر + قائمة الأوامر | تفعيل |
| `bot/app.py:114` | `db.log_legacy_null_summary()` بعد إنشاء القاعدة | D6 |
| `tests/test_f01_l2_legacy_null_recovery.py` | **38 اختبارًا** (جديد) | P5 |
| `docs/OPERATIONS_RUNBOOK.md` §8 | صف الأمر + قسم تشغيلي كامل | P4 |
| `docs/proposals/…ADR.md` §v9 | قرار + معاملة + قيود (النصّ التاريخي محفوظ) | P4 |
| `.agent/PROGRESS.md` | سجل المهمة | AGENTS.md |

---

## 3) آلة الحالة وحدود المعاملة

### 3.1 الحالات

```
ABSENT ──(handler/durable write)──> HAS_OUTCOME(eligible|failed_*)
   │
   └─(قاعدة سابقة للعمود)──> LEGACY_NULL ──(/updates_skip_legacy)──> RESOLVED_LEGACY
                                  ▲                                      │
                                  └──────── رفض (لا تغيير) ◄─────────────┘
```

| الحالة | `processed_updates.outcome` | `update_outcome()` | مؤهّل؟ |
|---|---|---|---|
| `LEGACY_NULL` | `NULL` | `legacy_null` | ❌ |
| `RESOLVED_LEGACY` | **`NULL`** (بلا مسّ) | `operator_skipped` | ✅ |
| عادي | قيمة | القيمة | حسب `_ACK_ELIGIBLE` |

### 3.2 المعاملة (`bot/db.py:5314`)

```
BEGIN IMMEDIATE
  boundary  := settings['acknowledgment_boundary']
  processed := SELECT outcome FROM processed_updates WHERE update_id=?
  مفيش صف              ⇒ rollback ; unknown_update
  outcome IS NOT NULL  ⇒ rollback ; not_legacy
  id <= boundary       ⇒ rollback ; already_acknowledged
  INSERT OR IGNORE update_resolutions(id,'skip','legacy_null',reason,actor,now)
  rowcount != 1        ⇒ rollback ; already_resolved      ← فهرس فريد = CAS
  UPDATE update_failures SET outcome='legacy_null'
        WHERE update_id=? AND outcome='partial_or_unknown' ← بلا مسّ reason/failed_at
COMMIT
```

- **مفيش كتابة على `processed_updates`** إطلاقًا.
- **مفيش replay** ولا استدعاء handler ولا أي نداء خارجي.
- أي استثناء ⇒ `rollback` ⇒ ولا قرار ولا تصنيف.

### 3.3 سلوك ACK / dedupe

| المسار | قبل | بعد |
|---|---|---|
| `update_is_processed` (dedupe) | صف موجود ⇒ True | **بلا تغيير** ⇒ مفيش إعادة تنفيذ |
| `update_outcome` لصف NULL | `update_failures` (أو None) | `legacy_null` / `operator_skipped` |
| `_outcome_in_txn` | `NULL` | `legacy_null` / `operator_skipped` |
| `commit_batch_outcomes` | يكتب الصف | **بيتخطّاه** للصف القديم المحسوم |
| الحدّ | يتوقف عند NULL للأبد | يتقدّم بعد الحسم |
| `_ACK_ELIGIBLE` | 6 قيم | **بلا تغيير** |
| offset/الاستطلاع/الترتيب | — | **بلا تغيير** |

---

## 4) الاختبار والتحقّق

### 4.1 ما تم تنفيذه فعلًا

| الأمر | النتيجة |
|---|---|
| `python3 -m py_compile bot/{db,handlers,app,update_outcomes}.py` | ✅ نجح |
| `python3 -m py_compile tests/test_f01_l2_legacy_null_recovery.py` | ✅ نجح |
| سكربت تحقّق stdlib (`/tmp/l2_impl_check.py`) | **32/32 PASS** |

الفحوص الـ32 غطّت: الرصد/العدّ · استبعاد غير NULL · الفئة غير مؤهّلة · التصنيف عند الفتح
+ حفظ السبب/التوقيت + idempotency + عدم التوليد · رفض غير القديم/المجهول/تحت الحدّ ·
القرار + السجل + **بقاء NULL** · الحتمية · rollback عند فشل commit · تقدّم الحدّ ·
عزل الفشل السابق · إعادة التشغيل · تحذير البدء بلا تسريب.

### 4.2 ما **لم** يتم تنفيذه

| الأمر | الحالة |
|---|---|
| `pytest -q` (كامل) | **UNVERIFIED** — pytest غير مثبّت |
| `pytest tests/test_f01_l2_legacy_null_recovery.py` | **UNVERIFIED** — نفس السبب |
| `pyflakes` | **UNVERIFIED** — غير مثبّت |
| `bandit` | **UNVERIFIED** — غير مثبّت |
| `pip_audit` | **UNVERIFIED** — غير مثبّت |

**السبب:** البيئة أُعيد ضبطها (site-packages فيه `pip` بس)، وتثبيت الحزم ممنوع في هذه المهمة.
**لم يُثبَّت أي شيء.**

### 4.3 تغطية الاختبارات المكتوبة (38)

رصد/عدّ · استبعاد غير NULL · فئة غير مؤهّلة · تصنيف D5 (4 اختبارات) · قرار + سجل + NULL
· رفض غير القديم/المجهول/تحت الحدّ · idempotency · rollback · تقدّم الحدّ/عدم التقدّم ·
عزل الفشل · إعادة التشغيل · محلّل الأمر (11 حالة) · تفويض/مجموعة/`confirm` العادية ·
رسالة النجاح والتحذير · التكرار الحتمي · عدم replay · `/updates_status` (5) ·
تحذير البدء (2) · توافق الترقية · ثبات L1 (2).

---

## 5) القيود

1. **التحقّق الجزئي**: طبقة القاعدة مُتحقَّقة بالتنفيذ؛ طبقة الـ handlers
   (`updates_skip_legacy`, `_updates_status_text`) **لم تُنفَّذ** — تحتاج بيئة pytest.
2. الحدّ بيتقدّم في **دورة الاستطلاع الجاية**، مش لحظيًا.
3. `prune_processed_updates` ممكن يشيل الصف بعد ما الحدّ يعدّيه؛ الدليل الدائم هو
   `update_resolutions` (append-only، مش بيتقلّم).
4. «الانهيار/التزامن» مُحاكى داخل العملية (استثناء commit + فهرس فريد) — **مش** `kill`
   حقيقي ولا عمليات متعددة.
5. مفيش طريقة تثبت إن الصف القديم «نجح» أو «ضاع»؛ التصميم مابيدّعيش أي منهما.

---

## 6) تأكيد الإجراءات الممنوعة

**لم يحدث:** `git add`/staging · commit · push · fetch/pull · checkout · branch/ref change ·
PR · merge · rebase · deploy · release · remote CI · production DB · نداءات تيليجرام/
OpenHands/مزوّد حيّة · أسرار · إعادة تشغيل خدمة · تثبيت حزم · تغيير بيئة · Mini App/frontend ·
`reset`/`clean`/`force` · حذف واسع · تعديل خارج نطاق المصدر/الاختبارات/الوثائق/التقرير.

**HEAD `1296e153…` · tree `04f793b…` · refs 19/3 · reflog كما هو. مفيش أي نشر.**
