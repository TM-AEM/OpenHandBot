# OHB2-PHASE1-DEF010-CALLBACK-REF-CAPACITY-SAFETY-IMPLEMENTATION (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-CALLBACK-REF-CAPACITY-SAFETY-IMPLEMENTATION`
**Verdict:** `LOCAL_IMPLEMENTATION_COMPLETE` — تنفيذ محلي + تحقق محلي. **لا** مراجعة مستقلة (E6)،
**لا** قبول مالك (E7)، **لا** نشر (E8).

---

## 1. الحالة قبل/بعد

| البند | قبل | بعد |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | كما هو |
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | كما هو |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 31 / 36 / 0 / 9 | 0 / **31** / 36 / 0 / 9 |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | **بلا تغيير** |

**ملاحظة قياس:** `bot/db.py` مُعدَّل أصلًا في الشجرة (عمل WP-07 + `callback_refs` من مهام سابقة)، لذا
`git diff` يقارن بـHEAD ولا يُظهر دلتا هذه المهمة كسطور محذوفة. التغيير موصوف بدقة في §3 ويُثبته
grep/الاختبارات.

## 2. الملفات والبصمات

| المسار | الحالة | SHA-256 |
|---|---|---|
| `bot/db.py` | معدَّل (كان مُعدَّلًا قبل المهمة) | `3a66bcd2e3176955362bd88d35a0c0e026b7564dc50d289beea9a1b9fed458d0` |
| `bot/callback_refs.py` | جديد سابقًا، مُعدَّل الآن (89 سطرًا) | `6a7fd131aa524af5c197d80644ceefc7bc3dc661a7abf196eda8e72ae1387929` |
| `tests/test_callback_refs.py` | جديد سابقًا، مُعدَّل الآن (492 سطرًا) | `4fd4f1e004f7da355adff5e04ccbbf14082e2724cda490fd1f2f3a53b41c2147` |

لا تغيير في المخطط/الترحيل/الإعداد/التبعيات/`MAX_ROWS`/TTL/التصميم/`AGENTS.md`/`.agent`.

## 3. السبب الجذري والسلوك غير الآمن السابق

`Database._prune_callback_refs_nocommit` كان ينفّذ حذفين:

1. حذف المنتهي `expires_at <= now` بحدّ `PRUNE_BATCH` (مشروع)، **ثم**
2. **حذف الأقدم انتهاءً** `ORDER BY expires_at LIMIT ?` عندما `live > MAX_ROWS` — وهذا يحذف
   مراجع **غير منتهية** (حيّة) لصنع مساحة.

الأثر: عند امتلاء السعة بمراجع حيّة، كانت أزرار قائمة في محادثات نشطة تُبطَل صامتًا (الرمز يختفي ⇒
المستخدم يرى «قائمة قديمة» بلا سبب). هذا يخالف قرار المالك **A4-a** والمواصفة Rev 3 §5.2.

## 4. التنفيذ

### 4.1 `bot/callback_refs.py`

`class CallbackRefCapacityExhausted(RuntimeError)` مع `live` / `max_rows` / `action_scope`، ورسالة
`callback_refs capacity exhausted (live=N, max=M)` — **بلا رمز ولا `conversation_id`**.

### 4.2 `bot/db.py::_prune_callback_refs_nocommit`

حذف **المنتهي فقط** (`expires_at <= now`)، الأقدم انتهاءً، بحدّ `batch`. أُزيل فرع الإبطال الحيّ
بالكامل: `grep -c 'live > callback_refs.MAX_ROWS' bot/db.py` = **0**، وعدد جمل `DELETE` داخل
دالة التنظيف = **1**.

### 4.3 `bot/db.py::issue_callback_ref`

```text
for attempt in 0..ISSUE_RETRIES-1:
    with self._conn:                     # مالك المعاملة الوحيد: اتصال Database نفسه
        _cap_callback_refs_nocommit()    # تنظيف المنتهي فقط (A4-a)
        live = _count_callback_refs_nocommit()
        if live < MAX_ROWS:
            INSERT ...; return token     # commit عبر __exit__
    # هنا فقط: السعة ممتلئة
    _report_capacity_exhausted(live, scope)          # WARNING واحد
    raise CallbackRefCapacityExhausted(live, MAX, scope)
```

* **ذرّية الفشل:** الفحص والإدراج داخل معاملة واحدة؛ عند الامتلاء **لا يُنفَّذ INSERT** إطلاقًا،
  والمعاملة تُغلق بـcommit (تنظيف المنتهي فقط) قبل رفع الاستثناء ⇒ **لا كتابة جزئية، ولا معاملة أو
  قفل مفتوح**.
* **لا حذف لحيّ:** لا يوجد مسار في `issue` أو `prune` يحذف `expires_at > now`، ولا حتى المستهلَك غير
  المنتهي (يُحتسب حيًّا — §5).
* **التراجع:** لو رفع `INSERT` خطأ عابر/تصادم مفتاح، تُلغى المعاملة (بما فيها تنظيف هذه المحاولة)
  ويُعاد المحاولة ≤ 3 مرات كما كان؛ لا تغيير في عقد S-1.
* **المالك الوحيد:** نفس `self._conn` ونفس حدود المعاملة؛ لا اتصال/worker/مُنظِّف جديد.

### 4.4 المراقبة

`_report_capacity_exhausted` يسجّل **WARNING واحدًا لكل حدث رفض**:
`live=%d, max=%d, scope=%s` — أعداد ونطاق فقط. الاختبار يثبت غياب الرمز و`conversation_id` و`telegram_id`.

### 4.5 المتصلون (Caller safety)

`grep -rn "issue_callback_ref(" bot/` ⇒ **لا متصل إنتاجي** (الدالة بلا مستدعٍ بعد؛ الربط هو WP-2…WP-5
في §16.4 من المواصفة). لذلك:

* لا يوجد مسار اليوم يمكنه إصدار زر بحمولة غير صالحة أو الرجوع إلى معرّف خام — **لم تُلمس أي باني/معالج**.
* عقد المتصل المستقبلي موثّق في الاستثناء: يلتقط `CallbackRefCapacityExhausted` ⇒ **يحذف الزر أو
  يعرض الحارس fail-closed**، ولا يُصدر زرًّا غير قابل للاستخدام ولا يعرض نجاحًا مضلِّلًا.
* **لم يُوسَّع النطاق** إلى ترحيل البُناة/المعالجات أو `open:` الخام (ممنوع في هذه المهمة).

## 5. دلالات السعة (المطبَّقة)

| الحالة | السلوك |
|---|---|
| `expires_at > now` (غير منتهٍ، مستهلَك أو لا) | **حيّ**: لا يُحذف أبدًا، ويُحتسب في السعة |
| `expires_at <= now` | منتهٍ: يُحذف بالتنظيف المحدود (≤ 200/استدعاء) |
| `live >= MAX_ROWS` بعد التنظيف | رفض صريح `CallbackRefCapacityExhausted`، لا كتابة |
| مستهلَك + غير منتهٍ | يبقى حيًّا حتى انتهائه (لا يفتح سعة) |

## 6. الاختبارات (27 في الملف، منها 7 جديدة + 1 تمييزي)

| الاختبار | يثبت |
|---|---|
| `test_capacity_full_rejects_and_preserves_every_live_row` | رفض صريح + **تطابق حالة-بحالة** لكل صف حيّ (بما فيها `consumed_at`) |
| `test_capacity_failure_is_atomic_and_connection_stays_usable` | لا كتابة جزئية، الاتصال/المعاملة صالحان بعد 3 رفضات |
| `test_capacity_prunes_expired_then_issues` | المنتهي يُنظَّف ثم ينجح الإصدار |
| `test_prune_never_deletes_live_rows_above_capacity` | تنظيف فوق السعة يحذف **صفرًا** من الحيّ |
| `test_capacity_counts_consumed_but_unexpired_rows_as_live` | المستهلَك غير المنتهي حيّ |
| `test_capacity_warning_contract_is_bounded_and_sanitised` | 3 رفضات ⇒ 3 تحذيرات فقط، بلا رمز/cid/telegram_id |
| `test_capacity_exception_message_carries_counts_only` | نص الاستثناء أعداد فقط |
| `test_prune_has_no_live_eviction_path` (تمييزي) | `DELETE` واحد مقيّد بالانتهاء في المصدر |

الاختبارات حتمية: ساعة مُمرَّرة (`now=`)، SQLite مؤقت، بلا sleeps/شبكة/تيليجرام.

## 7. التحقق المحلي (أوامر ونتائج فعلية)

| الأمر | النتيجة |
|---|---|
| `pytest tests/test_callback_refs.py -q -p no:cacheprovider` | **27 passed** (2.38s) |
| `pytest -q --ignore=tests/*miniapp*` (19 ملفًا مستبعدًا) | **4284 passed, 0 failed** (331.44s, exit 0) |
| `pyflakes bot/ automation/ tools/ main.py tests/` | **exit 0** |
| `tools/check_quality_gates.py` | **G1–G7 OK** |
| `git diff --check` | نظيف |
| `.coverage` sha / `.pytest_cache` mtime | `7fc8c08d…` / `1795966070` — **بلا تغيير** |
| `grep -c 'live > callback_refs.MAX_ROWS' bot/db.py` | **0** |

**لم يُشغَّل:** اختبارات Mini App/frontend · CI · bandit/pip-audit (غير مطلوبة) · أي نداء شبكة/تيليجرام.

## 8. المخاطر المتبقية والاعتماديات

1. **الكثافة:** `conversation_actions` سيُصدر 7–8 مراجع/عرض بعد الربط؛ الوصول للسقف ⇒ زر مفقود
   (fail-closed) لا إبطال — مقايضة توافق مقبولة بقرار Q4. A4-b **غير مُنفَّذ**.
2. **حدّ التنظيف 200/استدعاء:** إن كان المنتهي > 200 والسعة ممتلئة، أول إصدار قد يُنظّف 200 ثم يرفض؛
   الإصدار التالي يُكمل. سلوك محدود ومقصود (لا حذف غير محدود).
3. **لا مسار UX مُختبَر بعد:** لا متصل إنتاجي ⇒ الاختبار يغطي طبقة البيانات والعقد فقط؛ الربط هو
   `WP-2…WP-5`.
4. **لا exactly-once:** أثر واحد على الأكثر لكل رمز.

**الاعتمادية التالية:** `WP-2` (ربط `status/cost/copy/full/txt`) وفق §16.4 في المواصفة.

## 9. الفصل بين الحالات

تنفيذ محلي ✅ · تحقق محلي ✅ · `E5` CI ❌ (لا push) · `E6` مراجعة مستقلة ❌ · `E7` قبول مالك ❌ ·
`E8` نشر ❌.
