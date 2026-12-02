# OHB2-PHASE1-DEF010-O1-O7-CALLBACK-REFS-LOCAL-IMPLEMENTATION (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-O1-O7-CALLBACK-REFS-LOCAL-IMPLEMENTATION`
**Mode:** تنفيذ محلي + تحقق محلي فقط. لا نشر، لا CI، لا Phase 2، لا مراجعة مستقلة.
**Verdict:** `PARTIAL` — طُبِّقت O-1…O-6 وتحقّق O-7، و**لم تُنفَّذ** الخطوة 8 من Stage 3
(ربط 8 بُناة لوحات + 14 معالجًا). لذلك **عيب DEF-010 ما زال قائمًا وقت التشغيل**.

> الضمانات المعلنة: **أثر واحد على الأكثر لكل رمز** فقط. **لا** exactly-once لتسليم تيليجرام،
> **لا** ذرّية بين SQLite وتيليجرام. ولا `E5`–`E8` ولا قبول مالك ولا مراجعة مستقلة.

---

## 1. خط الأساس والحفظ

| البند | قبل | بعد |
|---|---|---|
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | كما هو |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 30 / 30 / 0 / 9 | 0 / 30 / **33** / 0 / 9 (يشمل هذا التقرير) |
| `git diff --shortstat` | `1893+/115-` | `2069+/117-` |
| `.coverage` | `7fc8c08d…f855977a` | **نفسه** |
| `.pytest_cache` | mtime `1795966070` | **نفسه** |

**الحفظ:** `diff` بيانَي `git status --porcelain` = ثلاثة أسطر فقط: `?? bot/callback_refs.py`، `?? tests/test_callback_refs.py`، وهذا التقرير. لم يُحذف/يُنقل/يُعاد تسمية أي مسار قائم، ولم يُلمس أي
تعديل سابق. المسارات المعدَّلة الأربعة (`bot/db.py`, `docs/OPERATIONS_RUNBOOK.md`,
`tests/test_def011_a_option_b_limits.py`, `tests/test_def011_fs_offload.py`) كانت **معدَّلة أصلًا**.
(`.openhands/` غير موجود في الشجرة.)

## 2. التحقق من المتطلَّبات السابقة (قبل الاعتماد عليها)

| المتطلب | الدليل |
|---|---|
| **O-7** WP-07 منشور | `git merge-base --is-ancestor 30dfa0d HEAD` ⇒ true؛ `30dfa0d` = `feat: sync complete OHB2 WP-05/WP-06/WP-07 remediation work to main` (2026-11-21)؛ `origin/main == HEAD == 1296e15` |
| **OD-04** منفَّذ | `bot/app.py:107` `.concurrent_updates(False)` (+ تعليق `:92-97`) · `tests/test_u04_concurrency.py:115-116` |

## 3. مصفوفة التتبّع O-1…O-7

| # | المتطلب (مصدره) | التنفيذ | الاختبار | الحالة |
|---|---|---|---|---|
| **O-1** | 12 حرفًا `secrets.token_urlsafe(9)` — `docs/reviews/OHB2-WP06-PART2-OWNER-DECISION-BRIEFING.md:178-183`, spec `§3.3` | `bot/callback_refs.py:24-25,65-67` | `test_o1_*` (3) | `DONE` |
| **O-2** | TTL 30د / 5,000 / 200 — briefing `:185-190`, spec `§4.1` | `bot/callback_refs.py:28-33` · `bot/db.py:10529` (`expires_at = created + TTL`) | `test_o2_*` (4) | `DONE` |
| **O-3** | Boot hook + insert-path cap، بلا sweeper/worker — briefing `:191-196`, spec `§5.1-5.2` | `bot/db.py:10496-10499` (الإقلاع) · `:10554-10560` (cap) · `:10607-10641` (`prune` محدود `LIMIT`) | `test_o3_*` (4) | `DONE` |
| **O-4** | استهلاك مرّة واحدة **مكوِّن للمعاملة** (لا `BEGIN` داخل المساعد) — briefing `:197-202`, spec `§8.3`, S-5/S-6 | `bot/db.py:10571-10605` | `test_o4_*` (5) | `DONE` |
| **O-5** | جدول `callback_refs` + فهرسان، ترحيل 17→18 — briefing `:203-208`, spec `§3.1,§9` | `bot/db.py:1808-1836` (DDL) | `test_o5_*` (5) | `DONE` |
| **O-6** | تحديث الـRunbook في نفس التغيير — briefing `:209-214`, spec `§9.2b` | `docs/OPERATIONS_RUNBOOK.md:96,104-108` (العدد 28→29 + الاسم + ملاحظة دلالات) | `tests/test_doc_code_parity.py` (16) | `DONE` |
| **O-7** | WP-07 مُودَع أولًا — briefing `:215-226` | — (تحقق فقط) | §2 | `DONE` |
| **Stage 3 / خطوة 8** | ربط 8 بُناة لوحات + 14 معالجًا (`spec §10.1-10.2`) | **غير مُنفَّذ** | — | **`NOT DONE`** |

**متطلبات أمنية غير قابلة للتفاوض المُغطَّاة هنا:** S-1 (secrets/PK/retry≤3)، S-5 (`UPDATE … WHERE
consumed_at IS NULL` + `rowcount`)، S-6 (لا معاملة داخل المساعد)، S-7 (`now < expires_at` صارم،
ساعة واحدة)، S-8 (LIMIT + cap)، S-9 (فشل القاعدة غير قاتل في `prune`). **S-2/S-3/S-4/S-10/S-11**
تخصّ طبقة المعالجات ⇒ تبقى مع الخطوة 8.

## 4. الملفات ولماذا

| المسار | النوع | السبب |
|---|---|---|
| `bot/callback_refs.py` | **جديد** (72 سطرًا) | ثوابت O-1/O-2، مولّد الرمز، النطاقات المعروفة |
| `bot/db.py` | تعديل (+176/−2 صافي ضمن ملف معدَّل أصلًا) | DDL + فهرسان، استيراد الوحدة، خطاف الإقلاع، 6 دوال (`issue`, `lookup`, `consume_nocommit`, `prune`, `_cap`, `_prune_nocommit`, `count`) |
| `docs/OPERATIONS_RUNBOOK.md` | تعديل (ملف معدَّل أصلًا) | O-6: العدد 29 + اسم الجدول + ملاحظة الضمانات |
| `tests/test_callback_refs.py` | **جديد** (351 سطرًا) | 20 اختبارًا لـO-1…O-5 |
| `tests/test_def011_a_option_b_limits.py` | تعديل سطرين | حارس عدد الجداول 28→29 (مع تعليق يسمّي O-5) |
| `tests/test_def011_fs_offload.py` | تعديل سطرين | نفس الحارس (T-12) |

## 5. الترحيل والتوافق والتراجع

- **آلية:** `CREATE TABLE IF NOT EXISTS callback_refs` + `CREATE INDEX IF NOT EXISTS` داخل
  `_init_schema` — نمط المشروع نفسه (`bot/db.py:1255+`): بلا `ALTER`، بلا جدول إصدارات، بلا
  هجرات هابطة. **28 → 29 جدولًا.**
- **الذرّية/التكرار:** `executescript` واحد داخل `_init_schema`؛ التكرار آمن (`IF NOT EXISTS`);
  إقلاع جديد على قاعدة قديمة يضيف الجدول **فارغًا** بلا مساس بأي صف (اختبار
  `test_o5_migration_from_schema_17_database` يثبت بقاء صف `watched` قائمًا).
- **حفظ البيانات:** لا عمود يُضاف/يُعاد كتابته في أي جدول قائم؛ `callback_refs` جدول جديد بالكامل.
- **Rollback:** إسقاط الجدول يُبطل كل الرموز القائمة (المستخدم يرى رسالة «قائمة قديمة» عند
  الضغط) — تدهور آمن لا فقدان بيانات؛ الكود الجديد بلا قارئ للجدول لا ينكسر.
  لا down-migration (سياسة المشروع).
- **نموذج المالك الواحد:** لم تُضف أي عملية/worker/مجدول؛ التنظيف داخل مسار الإقلاع القائم
  ومسار الإدراج فقط.

## 6. التحقق المحلي (أوامر ونتائج فعلية)

| الأمر | النتيجة |
|---|---|
| `pytest tests/test_callback_refs.py` | **20 passed** |
| `pytest tests/test_doc_code_parity.py` | **16 passed** |
| `pytest tests/test_def011_a_option_b_limits.py tests/test_def011_fs_offload.py` | **61 passed** |
| `pytest -q -p no:cacheprovider --ignore=tests/*miniapp*` (19 ملف Mini App مستبعدة) | **4277 passed, 0 failed** (348.52s, exit 0) |
| `pyflakes bot/ automation/ tools/ main.py tests/` | **exit 0** |
| `tools/check_quality_gates.py` | **G1–G7 OK** |
| `git --no-pager diff --check` | نظيف |
| `.coverage` / `.pytest_cache` | sha `7fc8c08d…` / mtime `1795966070` — **بلا تغيير** |

**لم يُشغَّل:** اختبارات Mini App/frontend (خارج النطاق) · اختبارات الشبكة/تيليجرام/OpenHands الحيّة ·
bandit/pip-audit (غير مطلوبة لهذه المهمة) · CI.

**أول تشغيل للحزمة الكاملة كشف فشلين حقيقيين** في حارسين قديمين يثبّتان عدد الجداول = 28
(`test_no_schema_migration_or_reservation_ledger`, `test_T12_schema_table_count_unchanged`).
حُدِّث الحارسان إلى 29 مع تسمية `callback_refs` وربطها بـO-5 — وظيفتهما (منع جدول غير معتمد)
محفوظة، ولم يُخفَّض أي فحص.

## 7. القيود المتبقية

1. **DEF-010 ما زال قائمًا وقت التشغيل:** اللوحات ما زالت تُنتج `prefix:{conversation_id}` الخام،
   والمعالجات لا تُحلّ رموزًا ⇒ معرّف بطول 56 حرفًا يُطلق `ValueError` من `_btn`
   (`bot/keyboards.py:99-103`) كما اليوم.
2. **الضمان المُنفَّذ:** أثر واحد على الأكثر لكل رمز. **لا** exactly-once، **لا** ذرّية SQLite↔تيليجرام.
3. **سقف الإدراج** يضمن عدم النمو غير المحدود عمليًّا (≤ `MAX_ROWS` + 1 صف لحظيًّا) — لا يضمن
   عدًّا صارمًا لحظيًّا.
4. **R7 D-04** (TTL/إبطال لجدول الإثباتات) **لم يُلمس** — قيم المالك ما زالت مطلوبة.
5. **S-2/S-3/S-4/S-10/S-11** (حلّ مركزي، منع وصول الرمز للـAPI، تحقّق الملكية/النطاق في
   المعالجات، `_safe_answer`، السلوك عند التسليم المكرّر) تخصّ طبقة المعالجات ⇒ مؤجَّلة للخطوة 8.

## 8. الفصل بين الحالات

| الطبقة | الحالة |
|---|---|
| تنفيذ محلي | **PARTIAL** (O-1…O-6 ✅، الربط ❌) |
| تحقق محلي (`E3`/`E4`) | ✅ للحزمة المُنفَّذة (4277 passed) |
| `E5` CI | ❌ لم يُشغَّل (لا push) |
| `E6` مراجعة مستقلة | ❌ لم تبدأ |
| `E7` قبول مالك | ❌ |
| `E8` نشر | ❌ |

## 9. حالة Git النهائية

`HEAD 1296e153…` · staged 0 · modified 30 · untracked 32 · deleted 0 · ignored 9 ·
`2069+/117-` · لا commit/push/fetch/branch/stash/PR/merge · الحزم السابقة (QW، F-01، OD-02،
WP-01، D-12، WP-03) كما هي بلا مساس.

## 10. الخطوة التالية (واحدة)

`OHB2-PHASE1-DEF010-STAGE3-WIRING`: تحويل 8 بُناة لوحات إلى إصدار رموز
(`db.issue_callback_ref`) + حلّ/استهلاك في 14 معالجًا بالترتيب المُلزِم (spec §6.2) مع
تحديث اختبارات الحمولات (~28 ملفًا) واختبارات S-2/S-3/S-4/S-10/S-11.
