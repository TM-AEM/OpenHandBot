# OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION (2026-11-30)

**Task ID:** `OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION`
**Verdict:** **`DONE`** (محلي) — 3 قرارات منفّذة/مثبَّتة، 1 تصميم مسجَّل بقيمة محجوبة، 1 بند محجوب بتحقّق قراءة فقط.
**Authorization:** موافقة المالك على توصيات `OHB2-PHASE1-OWNER-DECISION-PACK` فقط. **لا** قبول WP-01، **لا** PR #7، **لا** نشر.

`E3`+`E4` موجودان · `E5` (CI) = 0 · `E6` (مراجعة مستقلة) = 0 · `E7` (قبول مالك) = 0 · `E8` (نشر) = 0.

---

## 1. خط الأساس والحالة النهائية

| البند | baseline | final |
|---|---|---|
| Branch / HEAD / tree | `main` / `1296e153…` / `04f793b7…` | **كما هو** |
| upstream | `origin/main` = `1296e15` | كما هو (لا شيء منشور) |
| refs / backups / stash | 19 / 3 / 0 | كما هو |
| staged / deleted / ignored | 0 / 0 / 9 | 0 / 0 / 9 |
| modified / untracked | 27 / 24 | **29 / 27** |
| `git diff --shortstat` | `1756+/101-` | `1829+/115-` |
| `.coverage` sha256 | `7fc8c08d…f855977a` | **نفسه** |
| `.pytest_cache` mtime | `1795966070` | **نفسه** |

**الحفظ:** `diff` بين بيانَي `git status --porcelain` قبل/بعد = **4 أسطر إضافية فقط**:

```
 M bot/attachments.py
 M tests/test_wp03_handler_outcome_and_send_guards.py
?? docs/decisions/OHB2-R7-D04-APPROVED-DESIGN-RECORD-20261130.md
?? tests/test_d12_limits_semantics.py
(+ هذا التقرير)
```

لا ملف سابق فُقد أو استُبدل. لا `git add/reset/clean/checkout/stash`.

---

## 2. القرارات: تنفيذ وقياس

### 2.1 `OD-04` / `DEF-006` — **Option A** (مثبَّت)

| البند | قبل | بعد |
|---|---|---|
| `bot/app.py` | `.concurrent_updates(False)` + تعليق يذكر أن التزامن «ممنوع بلا إثبات» | نفس الإعداد + تعليق يسجّل **قرار المالك 2026-11-30 (Option A)** |
| `docs/OPERATIONS_RUNBOOK.md:252-254` | يوثّق `concurrent_updates(False)` ⇒ `max_concurrent_updates == 1` وتسلسل `update_queue` | **مطابق، بلا تغيير** |
| `tests/test_u04_concurrency.py:113-116` | يثبت `app.concurrent_updates == 1` و`_update_processor.max_concurrent_updates == 1` | **مطابق، بلا تغيير** |

**لا ادعاء سلامة تزامن مستقل:** السياسة تعتمد على التسلسل (لا تزامن)؛ ولا مراجعة `E6`.

### 2.2 `D-12` / `DEF-011-A` — **Option A** (توثيقيّ، بلا تغيير أي حدّ)

* `bot/attachments.py:71-75` — بند صريح: الثلاثية (`max_per_file = 3 MiB`, `max_total = 3 MiB`, `max_files = 10`) تبقى، والنتيجة الصريحة `max_total == max_per_file` ⇒ **ملف واحد بالحجم الكامل**، و`max_files = 10` لا يُبلَغ إلا بملفات أصغر. لا حصص جديدة، لا تفعيل `max_bytes_per_batch`.
* `tests/test_d12_limits_semantics.py` (**جديد، 4 اختبارات**) يثبّت: `MAX_ATTACHMENT_BYTES == 3 MiB` · `MAX_ITEMS_PER_BATCH == 10` · `MAX_STAGING_TOTAL_BYTES == 64 MiB` (بلا تغيير) · `TOTAL // PER_FILE == 1`.
* **`DEF-011` يبقى `PARTIAL`** — A مغلق اتجاهيًّا فقط، وبقية النطاق غير مكتملة/غير مراجَعة.

### 2.3 `OD-02` — **Option B** (منفَّذ على المسار الحتميّ الوحيد الموجود)

| المسار | قبل | بعد |
|---|---|---|
| `TextDocumentTooLargeError` + إشعار ناجح | `mark_failed_permanent` ⇒ `failed_permanent` (غير مؤهّل ⇒ تجميد الحدّ) | **`mark_rejected_ineligible` ⇒ `rejected_ineligible` (مؤهّل)** |
| `TextDocumentTooLargeError` + **فشل الإشعار** | كان يُسجَّل غير مؤهّل لكن بلا تمييز سبب | **`mark_display_failed` ⇒ `failed_transient`** (إعادة محاولة، غير مؤهّل) |
| فشل غير متوقّع | `failed_permanent` | **كما هو** (حجر يدوي، fail-closed) |

**إعادة استخدام معماري، بلا اختراع:** `rejected_ineligible` موجود أصلًا في `bot/update_outcomes.py` وضمن `_ACK_ELIGIBLE`، و`mark_update_outcome`/`commit_batch_outcomes`/`_outcome_in_txn` تتعامل معه بلا أي تغيير ⇒ **لا تغيير مخطط، لا هجرة، لا parity جديد**.
**قيدان ملزمان:** (1) النتيجة تُسجَّل **فقط** بعد `_safe_send_html` الناجح؛ (2) النتيجة تدخل `processed_updates` (مصدر الديدَب والحدّ) عبر المسار القائم ⇒ `acknowledgment_boundary` يتقدّم صحيحًا.

**غير منفَّذ ومسجَّل صراحةً:**
- `/updates_status` و`/updates_skip` ومخطط التدقيق (جدول/أعمدة) — **لم يُصرَّح بها في هذا الأمر**، ولم تُختلق.
- شرط «فحص التخطّي قبل إرسال `N`» **لا حامل له** بعد (لا سطح تخطّي) ⇒ مسجَّل كشرط إلزامي لأي تنفيذ لاحق لسطح التخطّي.

### 2.4 `DEF-010` Part 2 / `O-1..O-7` — **BLOCKED** (تحقّق قراءة فقط)

| الفحص | النتيجة |
|---|---|
| `grep -rn callback_refs bot/` | **صفر** ⇒ DDL/كود غير موجود |
| WP-07 منشور؟ | **لا** — `git diff HEAD -- bot/app.py` = `15+/3-` (شجرة عمل فقط)، `git log -1 -- bot/app.py` = `1296e15` |
| `origin/main` | `1296e153…` = `HEAD` ⇒ لا نشر |

**O-7 غير محقَّق ⇒ B4 محجوب.** ما يفتحه: (1) نشر WP-07 عبر commit/push/CI (غير مُصرَّح)، (2) `OD-04` (**مُعتمد الآن**)، (3) `O-5`/`O-6` عند التنفيذ.

### 2.5 R7 `D-04` — تصميم مسجَّل، قيمة واحدة محجوبة

`docs/decisions/OHB2-R7-D04-APPROVED-DESIGN-RECORD-20261130.md`:

| القرار | الحالة |
|---|---|
| `OD-R7-D04-SCHEMA-01` | موافقة **مشروطة** (شروط: تثبيت/استرجاع، تكامل، مراجعة مستقلة) |
| `OD-R7-D04-AUTH-03` | **A1** مسجَّل |
| `OD-R7-D04-LIFECYCLE-04` | TTL قصير + إبطال صريح **مسجَّل**؛ **القيمة الرقمية محجوبة** |
| `OD-R7-D04-INTEGRATION-05` | **مؤجَّل** صراحةً |

**القيمة الناقصة (لم تُخمَّن):** مدة TTL بالثواني، وتعريف حدث «الإبطال النظامي» (من يُطلقه ومتى) — لا يوجد أي منهما في المصدر authoritative (`SCHEMA-V4 pack:342,467` يسجّلها `Pending / Not selected`). **لا DDL، لا مخطط حيّ، لا تكامل تطبيقي.**

---

## 3. التحقق

| الأمر | النتيجة |
|---|---|
| `pytest -q tests/test_wp03_handler_outcome_and_send_guards.py tests/test_d12_limits_semantics.py tests/test_u04_concurrency.py tests/test_reply_txt_file_button.py` | **120 passed** (11.04s) |
| الاختيار الآمن غير Mini App (4252 اختبارًا، 20 `--ignore`) | **4252 passed · 0 failed · 0 skipped · 0 errors · 0 warnings · exit 0 · 342.93s** |
| اتصالات خارجية | **0** (`EXTERNAL_CONNECT_TOTAL=0`) |
| `pyflakes bot/ automation/ tools/ main.py tests/` | exit **0** |
| `tools/check_quality_gates.py` | **G1…G7 PASS** · `quality gates: OK` |
| `git diff --check` | نظيف |

**الاستثناءات:** كل `tests/test_miniapp_*.py` (17 ملفًا) · `tests/test_real_http_miniapp_download.py` · `tests/test_frontend_ops.py` · `tests/frontend/`. **الثلاثة المرخَّصة** لم تُشغَّل هنا ولم تُعدَّل.
**التغطية:** لم تُقَس في هذه المهمة (لا حاجة لقرار ratchet)؛ `.coverage` و`.pytest_cache` بلا لمس؛ لا كتابة تغطية داخل المستودع.

---

## 4. الملفات المتغيرة

| المسار | نوع | السبب |
|---|---|---|
| `bot/handlers.py` | تعديل | `mark_rejected_ineligible` + مسار `TextDocumentTooLargeError` (OD-02 B) + docstring `mark_failed_permanent` |
| `bot/app.py` | تعديل | تسجيل قرار `OD-04` Option A في التعليق (السلوك بلا تغيير) |
| `bot/attachments.py` | تعديل | توثيق D-12 Option A والنتيجة «ملف واحد بالحجم الكامل» |
| `tests/test_wp03_handler_outcome_and_send_guards.py` | تعديل | استبدال اختبار السلوك القديم باختبارين (إشعار ناجح/فاشل) |
| `tests/test_d12_limits_semantics.py` | جديد | 4 اختبارات قفل دلالات الحدود |
| `docs/decisions/OHB2-R7-D04-APPROVED-DESIGN-RECORD-20261130.md` | جديد | سجل تصميم D-04 (A1 + lifecycle) |
| `.agent/PROGRESS.md` | تعديل (append-only) | بلوك هذه المهمة |
| `docs/reviews/OHB2-PHASE1-OWNER-APPROVED-DECISIONS-LOCAL-EXECUTION-20261130.md` | جديد | هذا التقرير |

**لم يُلمَس:** أي كود Mini App/الواجهة، أي اختبار Mini App، `pytest.ini`، `requirements*.txt`، `.github/**`، `.venv/`، `.coverage`، `.pytest_cache`.

---

## 5. المتبقّي

1. **OD-02 الناقص:** سطح التدقيق/التخطّي (`/updates_status`, `/updates_skip`, مخطط) يحتاج تفويضًا صريحًا منفصلًا + بوابة `O-5`-المكافئة لعدد الجداول.
2. **DEF-010 P2:** محجوب بـ`O-7` (نشر WP-07).
3. **R7 D-04:** قيمة TTL + تعريف الإبطال.
4. **WP-01 / PR #7 / النشر:** بلا تفويض.
5. `DEF-011` يبقى **PARTIAL**.

---

## 6. تأكيدات

- **لا نشر:** صفر staging/commit/push/fetch/pull/branch/PR/merge/deploy/release، وصفر CI/GitHub/API/شبكة.
- **لا مراجعة مستقلة** ولا Phase 2؛ لا قبول مالك مُدَّعى.
- **لا تثبيت** ولا تغيير بيئة؛ `.venv` كما هو.
- **نطاق Mini App لم يتوسّع**؛ الاختبارات الثلاثة المرخَّصة لم تُعدَّل.
- `F-04` CI يخصّ `1296e15` فقط ولا يصادق هذه الشجرة.
