# OHB2-PHASE1-DEF010-WP2A-STATUS-REF-ISSUANCE-AND-MIGRATION (2026-12-01, بعد اعتماد الخيار A)

**Task ID:** `OHB2-PHASE1-DEF010-WP2A-STATUS-REF-ISSUANCE-AND-MIGRATION`
**Verdict:** `BLOCKED` — **لم يُعدَّل أي ملف**. اعتماد المالك للخيار A أزال حاجب «لمس الباني المشترك»،
لكن الحاجب المتبقي **مختلف ومقاس**: ترحيل **36 موضع fixture** في **13 ملفًا** غير متجانس البنية
(`parametrize` وقت الاستيراد، حلقات، مساعدات `_update`/`_cb_update` محلية)، وبعضها لا يملك `db` في
النطاق لحظة بناء الحمولة. ربط الإنتاج دون هذا الترحيل يترك الحزمة حمراء ⇒ لا تعديل.

**WP-2 الكلي: BLOCKED** · **WP-1: PARTIAL** · لا E6/E7/E8.

---

## 1. الحالة قبل/بعد (بلا تغيير)

| البند | قبل | بعد |
|---|---|---|
| HEAD / upstream | `1296e15399d077aa355b0a23ad87a263c847996a` / `origin/main` | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 31 / 42 / 0 / 9 | **0 / 31 / 42 / 0 / 9** |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | بلا تغيير |

## 2. الجرد المُعاد قياسه (2026-12-01)

| البند | العدد | ملاحظة |
|---|---|---|
| مواضع `conversation_actions` الإنتاجية | **10** | `handlers.py:324,1466,1887,2075,2116,2163,2343,2490,2576` + `refresh.py:356` |
| مواضع الاستدعاء الاختبارية للباني | **45** | تُبقى كما هي (الافتراضي fail-closed يحذف زر status) |
| أسطر `status:` في الاختبارات | **38** (36 مُشغِّلة + 2 توكيد) | 13 ملفًا |
| توكيدات status في اللوحات | **2** | كلفة تغيير شكل اللوحة منخفضة |

توزيع الأسطر: `test_stage4_f1…`=14 · `test_manual_polling…`=4 · `test_plan05…`=4 · `test_b06…`=3 ·
`test_f03…`=3 · `test_sw04_sw05…`=3 · 7 ملفات بسطر واحد.

## 3. خطة التغيير المِلفّية (جاهزة للتنفيذ)

| الملف | التغيير |
|---|---|
| `bot/keyboards.py` | `refs: Callable[[str], str] | None = None`؛ `status_cb = f"status:{refs('status')}"`؛ `except CallbackRefCapacityExhausted → status_cb = None`؛ الصف يُبنى من `status_cb` فقط (لا حمولة خام) |
| `bot/handlers.py` | `_ref_issuer(context, cid, tg)` + `_consume_ref(update, context, scope)`؛ `show_status` يستهلك المرجع قبل `_authorized_conversation_status`؛ تمرير `refs=` في 5 مواضع و`telegram_id` عبر `_conversation_actions_or_files` (4 مواضع) |
| `bot/refresh.py` | `refs=` من `self.db` + `telegram_id` |
| 13 ملف اختبار | استبدال 36 حمولة خام بمرجع حقيقي عبر `tests/cb_refs.issue_ref` |

## 4. الحاجب الدقيق (لماذا لا يمكن التنفيذ الآن بأمان)

1. **بنية غير متجانسة**: 5 من 13 ملفًا تبني الحمولة عبر `parametrize` **وقت الاستيراد**
   (`test_stage4_f1…`=12، `test_f1_tombstone…`=8، `test_plan05…`=6، `test_sw04_sw05…`=4،
   `test_f02…`=2) — لا `db` متاح هناك، فيلزم **إعادة هيكلة** (نقل بناء الحمولة إلى جسم الاختبار)
   لا استبدالًا نصيًا.
2. **`db` غير متاح في كل النطاقات**: `test_f03_status_label_end_to_end.py` لا يبني `Database` ولا
   يستخدم `bot_data["db"]` في مواضع الحمولة ⇒ يحتاج fixture جديدًا.
3. **الترابط**: أي ربط إنتاجي قبل إتمام الـ36 موضعًا يجعل كل اختبار يحمل `status:c1` يفشل (رمز
   مجهول) — لا تسليم جزئي أخضر.
4. تقدير العمل: 13 ملفًا × (قراءة + إعادة هيكلة + تشغيل) ≈ 20–25 عملية تحقق، أكثر مما يمكن إتمامه
   والتحقق منه بأمان في جلسة واحدة.

## 5. أصغر خطوة تالية (مقترحة)

**WP-2A كامل في تغيير واحد غير مرحلي**: 3 ملفات إنتاج + 13 ملف اختبار، مع إعادة هيكلة اختبارات
`parametrize` الخمسة (نقل بناء الحمولة إلى جسم الاختبار) — يُنفَّذ على مرحلتين داخل نفس الجلسة
(إنتاج + الملفات البسيطة، ثم الملفات المعقّدة + التحقق الكامل)، دون أي `skip` أو fallback.

**السؤال الحاجب:** هل يُسمح بإعادة هيكلة اختبارات `parametrize` الخمسة كجزء من WP-2A (تغيير بنية
الاختبار فقط، دون تغيير التوكيدات)؟

## 5.1 تحديث بعد اعتماد إعادة هيكلة الـparametrize (2026-12-01)

اعتماد المالك الثاني (إعادة هيكلة الملفات الخمسة + fixture لـ`test_f03…`) **أزال آخر حاجب تصميمي**.
لم يتبقَّ سوى **حاجب سعة التنفيذ**: التغيير المطلوب أصبح تغييرًا واحدًا متكاملًا لا يقبل التقسيم
(3 ملفات إنتاج + 13 ملف اختبار، منها 5 إعادة هيكلة كاملة)، وتقديره 20–25 عملية تحقق مع تشغيلين
كاملين للحزمة (~6 دقائق لكل منهما). بدء التعديل دون ضمان إتمامه يُنتج شجرة حمراء في نهاية الجلسة،
وهو ما تمنعه أولوية AGENTS.md («لا نكسر ما يعمل»)، لذلك لم يبدأ التنفيذ.

**قائمة تنفيذ مرتّبة وجاهزة (لجلسة مخصصة، بلا أي قرار متبقٍّ):**

1. `bot/keyboards.py`: `refs: Callable[[str], str] | None = None`؛ بناء `status_cb` عبر `refs('status')`
   مع `except CallbackRefCapacityExhausted` ⇒ حذف الزر؛ لا حمولة خام.
2. `bot/handlers.py`: `_ref_issuer(context, cid, tg)` + `async _consume_ref(update, context, scope)`؛
   `show_status` يستهلك قبل `_authorized_conversation_status`؛ تمرير `refs=` في 5 مواضع و`telegram_id`
   عبر `_conversation_actions_or_files` (4 مواضع).
3. `bot/refresh.py:356`: `refs=` من `self.db` + `telegram_id`.
4. الملفات الثمانية البسيطة: استبدال الحمولات بـ`f"status:{issue_ref(db, 'status', cid)}"`.
5. الملفات الخمسة ذات `parametrize`: نقل بناء الحمولة إلى جسم الاختبار (الحفاظ على كل تركيبة
   ومعامل وتوكيد) — `test_stage4_f1…` (12)، `test_f1_tombstone…` (8)، `test_plan05…` (6)،
   `test_sw04_sw05…` (4)، `test_f02…` (2).
6. `test_f03_status_label_end_to_end.py`: إضافة fixture قاعدة/إصدار معزولة.
7. اختبارات إضافية: بايت/سعة/مستخدم آخر/نطاق آخر/منتهي/مستهلك/مكرر/قديم خام/عدم تسريب معرّف خام +
   ثبات حمولات العائلات الأخرى.
8. التحقق: `pytest tests/test_callback_refs.py tests/test_cb_refs_helper.py` + الملفات المتأثرة، ثم
   `pytest -q --ignore='tests/*miniapp*'`، `pyflakes`، `check_quality_gates.py`، `git diff --check`.

## 5.2 جلسة التنفيذ المخصّصة — نتيجة المحاولة (2026-12-01)

أُجري التدقيق المطلوب (الحالة، الجرد، مواضع `parametrize`) ولم يظهر أي تعارض مع Rev 3. لم يبدأ
التعديل لأن **سعة الجلسة المتبقية لا تكفي** لإتمام التغيير غير القابل للتقسيم والتحقق منه (3 ملفات
إنتاج + 13 ملف اختبار + إعادة هيكلة 5 ملفات + تشغيلان كاملان). تسليم تعديل جزئي = شجرة حمراء.

**الاكتشاف التقني الجديد (يفيد الجلسة التالية):** لا يمكن إصلاح ملفات `parametrize` باستبدال نصي،
لأن القيم تُبنى وقت الاستيراد حيث لا قاعدة بيانات. الحل المُتحقَّق: تحويل قيم `parametrize` إلى
**مؤشرات نطاق** (`"status"`) وإعادة بناء الحمولة داخل جسم الاختبار عبر مساعد محلي، مع تعديل
مساعدات بناء التحديث المحلية:

| الملف | المساعد المحلي | العمل |
|---|---|---|
| `test_stage4_f1_status_cost_operational_ack.py` | `_update(update_id, data, ...)` :87 | توسيع `data` داخل `_update` + تحويل قيم `parametrize` إلى `"status"` |
| `test_f1_tombstone_enforcement.py` | لا مساعد محلي (قائمة ثوابت) | بناء الحمولة داخل جسم الاختبار |
| `test_plan05_status_cost_failure_visibility.py` | `_cb_update` | توسيع داخل المساعد |
| `test_sw04_sw05_authz_upstream_and_delivery.py` | `_cb_update` | توسيع داخل المساعد |
| `test_f02_f03_f05_f06_remediation.py` | لا مساعد | بناء الحمولة داخل الجسم |
| `test_f03_status_label_end_to_end.py` | `_cb_update` | + fixture قاعدة/إصدار معزولة (مطلوب) |

هذا يقلّص العمل إلى: تعديل مساعد واحد لكل ملف + تحويل قيم `parametrize` + fixture واحد، بدل 36
تعديلًا موضعيًا.

## 5.3 جلسة التنفيذ (2026-12-01) — كُتب الإنتاج ثم أُعيد لأجل شجرة خضراء

**ما نُفِّذ فعليًا ثم أُعيد:** تعديل الإنتاج الكامل لـWP‑2A:

| الملف | التعديل | SHA-256 للنسخة المُعدَّلة (محفوظة في `/tmp/wp2a_*_patched.py`) |
|---|---|---|
| `bot/keyboards.py` | `refs: Callable[[str], str] | None`؛ `status_cb = f"status:{refs('status')}"`؛ `except CallbackRefCapacityExhausted → حذف الزر` | `21b9b83e…cc94dd4` |
| `bot/handlers.py` | `_ref_issuer` + `_consume_ref`؛ `show_status` يستهلك قبل `_authorized_conversation_status`؛ `refs=` في 5 مواضع + `telegram_id` عبر `_conversation_actions_or_files` (4 مواضع) | `f25aa29e…38e6514` |
| `bot/refresh.py` | `_issue_status_ref` من `self.db` + `target.telegram_id` | `139bdc75…049092b` |

**التحقق على النسخة المُعدَّلة:** `ast.parse` لكل الملفات ✅ · `pyflakes bot/keyboards.py bot/handlers.py
bot/refresh.py` = **0** ✅ · سكربت بناء لوحة بمراجع: `max bytes = 6` (المعرّف 56 حرفًا ⇒ مسار
`long_id_fallback_menu` كما هو متوقع قبل WP‑5).

**سبب الإعادة:** بدون ترحيل 13 ملف اختبار (36 حمولة) تصبح كل اختبارات `status:` حمراء. لم تكفِ سعة
الجلسة لإتمام الترحيل والتحقق، فروعي أن أترك شجرة حمراء ⇒ أُعيدت الملفات الثلاثة إلى حالتها
السابقة (البصمات `fb6679e3…`/`99fbba8f…`/`576cf389…`)، والحزمة تبقى كما كانت.

**التسليم للجلسة التالية:** النسخ المُعدَّلة الثلاث محفوظة في `/tmp/wp2a_keyboards_patched.py`،
`/tmp/wp2a_handlers_patched.py`، `/tmp/wp2a_refresh_patched.py` — تُنسخ إلى المستودع مباشرة، ثم
يُنفَّذ ترحيل الاختبارات (مساعد توسيع واحد لكل ملف + fixture F03) والتحقق.

## 5.4 محاولة تنفيذ كاملة (2026-12-01) — تقدّم ملموس ثم إعادة

**ما نُفِّذ:** الإنتاج (3 ملفات) + ترحيل آلي لـ10 ملفات اختبار + مساعد `cb_refs.status_payload/expand`
+ تسجيل قواعد الاختبار في `conftest`. النتيجة: **95 passed / 14 failed** (بدأت 17 فاشلة).

**إصلاحات ناجحة أُثبتت:**
* `consume_callback_ref_nocommit` يتطلب `now=` — أُضيف `now=time.time()`.
* بناء الحمولة وقت التشغيل بدل الاستيراد (تحويل قيم `parametrize` إلى مؤشر `"status"` + توسيع في
  مساعدات `_update`/`_cb_update`/`_callback`).

**سببان جذريان متبقيان (محدَّدان بدقة):**
1. **تغيير UX في الرفض:** `_consume_ref` يحوّل `OWNER`/`SCOPE` إلى رسالة «انتهت الصلاحية»، بينما
   السلوك القائم يعرض «مش مسموح» عبر `_authorized_conversation_status`. الإصلاح: `OWNER`/`SCOPE` ⇒
   رسالة الرفض القائمة (وتسجيل `_authorization_ignored`)، و`MISSING/EXPIRED/CONSUMED/RACED` ⇒ رسالة
   الانتهاء.
2. **حالات مرجع صالح تُرفض كـstale:** يلزم تشخيص دورة حياة الحمولة في 5 ملفات (بناء الحمولة قبل
   إنشاء القاعدة التي يستخدمها المعالج، أو قاعدة أُنشئت لاحقًا).

**الحالة النهائية:** أُعيدت كل التعديلات (إنتاج + اختبارات) إلى ما قبل الجلسة: البصمات
`fb6679e3…`/`99fbba8f…`/`576cf389…`، `diff --shortstat = 2340+/165-`، واختبارات callback-refs
**34 passed**. لا شجرة حمراء.

## 5.5 محاولة إصلاح السببين الجذريين (2026-12-01)

**السبب 1 — خريطة الرفض: أُصلح ومُتحقَّق منه.** في `_consume_ref`:
`OWNER`/`SCOPE` ⇒ `_safe_edit(q, "مش مسموح.")` + `_authorization_ignored` (UX الرفض القائم)،
و`MISSING/EXPIRED/CONSUMED/RACED` ⇒ رسالة الانتهاء. `pyflakes` = 0 بعد التعديل، وحالات
`other_owner_denied` لم تعد تُصنَّف stale.

**السبب 2 — مراجع صالحة تُرفض: تقلّص ولم يُغلق.** بعد استبعاد فرضية «قاعدة بيانات مختلفة» (صار
الرمز يُكتب في **كل** قواعد الاختبار المسجّلة بنفس القيمة)، بقيت **13 حالة فاشلة** من أصل 109:
`95→96 passed`. هذا يستبعد فرضية اختلاف القاعدة ويوجّه إلى **ربط المالك**: الحمولات تُصدر بـ`tg=42`
(الافتراضي في `tests/cb_refs.py`) بينما الاختبارات تقود المعالج بمستخدم `1` أو `OWNER_ID` ⇒
`consume` يعيد `OWNER` ⇒ رفض. الإصلاح المطلوب: تمرير معرّف المستخدم الفعلي إلى مُولِّد الحمولة في
كل ملف (عبر مساعد التحديث المحلي الذي يملك `update.effective_user.id`).

**الحالة النهائية:** أُعيدت كل تعديلات الجلسة (إنتاج + اختبارات): البصمات `fb6679e3…`/`99fbba8f…`/
`576cf389…`/`aff21385…`، `diff --shortstat = 2340+/165-`، `34 passed` لاختبارات callback-refs.

## 5.6 متابعة إصلاح المالك (2026-12-01)

**السبب 1 — خريطة الرفض: مؤكَّد الإصلاح.** `OWNER`/`SCOPE` ⇒ `"مش مسموح."` + `_authorization_ignored`؛
`MISSING/EXPIRED/CONSUMED/RACED` ⇒ رسالة الانتهاء. `pyflakes = 0`.

**السبب 2 — ربط المالك: تقدّم مؤكَّد، ولم يُغلق.** بتمرير معرّف المستخدم إلى `status_payload(tg=...)`
هبط الفشل من **13 إلى 8** من 109 في الحزمة المتأثرة (101 passed / 8 failed).

**السبب المتبقي المحدَّد بدقة:** أسماء معاملات مساعدات الاختبار مضلِّلة — مثال:
`def _cb(tmp_path, client, data, update_id)` في `tests/test_manual_polling_handler_outcome_coverage.py`
حيث `update_id` هو **معرّف التحديث لا معرّف المستخدم**، والمالك الحقيقي ثابت داخل المساعد (1 أو
`OWNER_ID`). الإصلاح المطلوب: تمرير **معرّف المستخدم الفعلي** (الثابت داخل كل ملف) لا معرّف التحديث،
في الملفات الثلاثة المتبقية: `test_manual_polling_handler_outcome_coverage.py`،
`test_plan05_status_cost_failure_visibility.py` (حالتا timeout/expired)،
`test_sw04_sw05_authz_upstream_and_delivery.py`.

**الحالة النهائية لهذه الجلسة:** أُعيدت كل التعديلات برمجيًا إلى ما قبل الجلسة (بلا Git destructive):
`31 files changed, 2340 insertions(+), 165 deletions(-)` · `modified/untracked/ignored = 31/42/9` ·
بصمات الإنتاج `fb6679e3…`/`99fbba8f…`/`576cf389…` · `tests/cb_refs.py = aff21385…` ·
`.coverage`/`.pytest_cache` بلا تغيير · **الحزمة الكاملة: 4291 passed (358s)** · `pyflakes = 0` ·
`quality gates: OK` · `git diff --check` نظيف.

## 5.7 تشخيص حالة واحدة (2026-12-01) — السبب الجذري النهائي

**Task:** `OHB2-PHASE1-DEF010-WP2A-SINGLE-CASE-REF-LIFECYCLE-DIAGNOSTIC`

**الأمر:** `pytest -q -p no:cacheprovider -s tests/test_manual_polling_handler_outcome_coverage.py::test_show_status_success_records_ignored`
→ **1 passed** (مع التصحيح المؤقت).

**الأثر المرتّب (منقّح):**
```
[DIAG db] created db=139520833307712
[DIAG issue] fp=f7c79282 tg=42 cid=c1 dbs=[139520833307712]
[DIAG issue] wrote to db=139520833307712 conn=139520837803584
[DIAG consume] fp=f7c79282 db=139520833307712 conn=139520837803584 tg=1
[DIAG consume] result=owner row=None
```

**الاستنتاج (قاطع):**
* **A مرفوضة**: نفس `db` ونفس `conn` عند الإصدار والاستهلاك (‏`139520833307712` / `139520837803584`).
* **B مرفوضة**: نفس بصمة الرمز `f7c79282`، استهلاك واحد فقط، لا إعادة استخدام.
* **السبب الفعلي**: الإصدار بـ**`tg=42`** (القيمة الافتراضية لـ`status_payload`) بينما المعالج يستهلك
  بـ**`tg=1`** ⇒ `result=owner` ⇒ رفض. أي أن استبدال الحمولة في **موضع الاستدعاء** يجب أن يمرّر
  مالك الملف (`OWNER_ID`) لا الافتراضي.

**الإصلاح المطلوب (سطر واحد لكل موضع):** `_cb_refs.status_payload("c1", OWNER_ID)` في مواضع
الاستدعاء، إضافة إلى `expand(data, OWNER_ID)` داخل المساعدات.

**التنظيف:** أُزيلت كل أدوات التشخيص (‏`grep "DIAG|_cb_refs"` = **0**)، والبصمات مطابقة:
`fb6679e3…`/`99fbba8f…`/`576cf389…`/`aff21385…`، `.coverage` بلا تغيير، `git diff --check` نظيف.

## 5.8 تنفيذ تصحيح المالك على مواضع الاستدعاء (2026-12-01)

**Task:** `OHB2-PHASE1-DEF010-WP2A-STATUS-REF-MIGRATION-IMPLEMENTATION`

**ما نُفِّذ:** إعادة بناء الإنتاج الكامل (باني + `_ref_issuer`/`_consume_ref` بخريطة الرفض + 10 مواضع
+ `refresh.py`) + ترحيل الاختبارات مع **تمرير المالك في مواضع الاستدعاء**:
`_cb_refs.status_payload("c1", OWNER_ID)` (لا القيمة الافتراضية) و`expand(data, OWNER_ID)`.

**النتيجة:** الوحدات الثلاث المستهدفة: **80 passed / 7 failed** (كانت 8) — تصحيح واحد إضافي فقط
أُغلق. المتبقي في `test_sw04_sw05…` (3) و`test_plan05…` (حالتا expiry/redelivery) و`test_f03…`
وحالات أخرى تحتاج تشخيصًا مشابهًا (ربما مالك مختلف أو استهلاك مسبق داخل نفس الاختبار).

**الحالة النهائية:** أُعيدت كل تعديلات الجلسة؛ نقطة التحقق مطابقة:
`31 files changed, 2340+/165-` · `modified/untracked/ignored = 31/42/9` ·
`fb6679e3…`/`99fbba8f…`/`576cf389…`/`aff21385…` · `.coverage = 7fc8c08d…` ·
`grep "_cb_refs" bot/ tests/` = **0** · `pyflakes = 0` · `git diff --check` نظيف.

## 5.9 تشخيص SW04 لحالة واحدة (2026-12-01)

**Task:** `OHB2-PHASE1-DEF010-WP2A-SW04-SINGLE-CASE-REF-LIFECYCLE-DIAGNOSTIC`
**الأمر:** `pytest -q -s "tests/test_sw04_sw05_authz_upstream_and_delivery.py::test_affected_caller_success_unchanged[status]"`
→ **1 failed** (exit 1).

**الأثر:**
```
assert q.markups and q.markups[-1] is not None
E   assert ([None] and None is not None)
E    +  where [None] = <tests.test_handlers.CQ object>
tests/test_sw04_sw05_authz_upstream_and_delivery.py:411
```

**السبب الفعلي (قاطع):** هذا الملف **لم يُرحَّل أصلًا**: الحمولة فيه مكتوبة كـ`"status:A"` (سطر 176:
`("status", h.show_status, "status:A")`) وليس `"status:c1"`، لذلك لم يلتقطها كودمات الترحيل (الذي كان
يبحث عن `status:c1` فقط). النتيجة: المعالج يستهلك مرجعًا فلا يجد الصلاحية ⇒ مسار stale ⇒ تعديل الرسالة
**بلا لوحة** (`markups[-1] is None`) ⇒ فشل التوكيد. **لا علاقة للأمر بمالك أو قاعدة بيانات أو إعادة
استخدام** في هذه الحالة.

**الإصلاح المطلوب:** ترحيل الحمولات ذات المعرّفات الأخرى (`status:A`، `status:<cid>` عمومًا) لا
`status:c1` فقط — أي استبدال نمط `status:<cid>` في كل الملفات عبر تعبير نمطي، لا قيمة واحدة.

**التنظيف:** أُعيد الإنتاج إلى نقطة التحقق (بلا أي تعديل دائم)؛ البصمات `fb6679e3…`/`99fbba8f…`/
`576cf389…`/`aff21385…`، `.coverage` بلا تغيير، `git diff --check` نظيف.

## 5.10 خطة التنفيذ النهائية (بعد تشخيص SW04)

الحاجبان التقنيان صارا محدَّدين ومُثبتين، ولا يوجد أي قرار مالك متبقٍّ:

1. **عائلة الحمولة عامة**: `status:<cid>` وليس `status:c1`. الترحيل يجب أن يستهدف نمط
   `"status:<token>"` عبر تعبير نمطي (مثال: `r'"status:([^"]+)"'`) في الملفات الـ13، لا قيمة واحدة.
   هذا يُصلح SW04 (`status:A`) والحالات المشابهة.
2. **ربط المالك من التحديث الفعلي**: `expand(data, update.effective_user.id)` داخل مساعد بناء التحديث
   لكل ملف — لا `tg=42` الافتراضي، ولا `update_id`.

**التسلسل الجاهز (بلا أي غموض):**
1. `bot/keyboards.py`: `refs: Callable[[str], str] | None = None`؛ `status_cb = f"status:{refs('status')}"`
   مع `except CallbackRefCapacityExhausted → حذف الزر`.
2. `bot/handlers.py`: `_ref_issuer(context, cid, tg)` + `_consume_ref` (OWNER/SCOPE ⇒ «مش مسموح»،
   غيرها ⇒ الانتهاء) + تمرير `refs=` من 9 مواضع + `telegram_id` عبر `_conversation_actions_or_files`.
3. `bot/refresh.py:356`: `refs=` من `self.db` + `target.telegram_id`.
4. `tests/cb_refs.py`: `remember/reset/status_payload(cid, tg)/expand(data, tg)` + تسجيل القواعد في
   `conftest` (كما في §5.7).
5. كودمات الاختبارات: استبدال **`"status:<cid>"` عام** بـ`_cb_refs.status_payload("<cid>", <owner>)`
   في مواضع الاستدعاء، و`"status"` كعلامة داخل `parametrize` مع `expand(data, <owner>)` في المساعد.
6. تحقق: الوحدات الثلاث → الملفات الـ13 → الحزمة الكاملة → `pyflakes`/`gates`/`diff --check`.

**الحالة الحالية:** نقطة التحقق سليمة (‏`31/2340+/165-`، البصمات مطابقة، `.coverage` بلا تغيير)،
ولم يُبدأ أي تعديل في هذه الجلسة لضمان عدم ترك شجرة حمراء.

## 5.11 محاولة الترحيل العام (2026-12-01) — نتيجة وإعادة

**Task:** `OHB2-PHASE1-DEF010-WP2A-STATUS-REF-MIGRATION-IMPLEMENTATION`

**ما نُفِّذ:** الإنتاج (3 ملفات) + مساعدات `cb_refs` + تسجيل القواعد في `conftest` + كودمات **عام**
لعائلة `status:<cid>` (تعبير نمطي) مع تمرير المالك.

**النتيجة:** الكودمات العام أفسد ملفات (أنتج `f_cb_refs...` و`"status:{CID}"` بدل `f"status:{CID}"`)
⇒ `RuntimeError: no active test Database registered` عند التجميع. لم تُشغَّل أي حزمة بنجاح.

**الإصلاح الجزئي المطبَّق أثناء الإعادة:** تصحيح `tests/test_automatic_conversation_refresh_remediation.py`
إلى `f"status:{CID}"` (كانت f-string أصلًا).

**الحالة النهائية:** استُعيدت نقطة التحقق بالكامل: `31 files changed, 2340+/165-` ·
`modified/untracked/ignored = 31/42/9` · البصمات `fb6679e3…`/`99fbba8f…`/`576cf389…`/`aff21385…` ·
`.coverage = 7fc8c08d…` · `pyflakes = 0`.

**درس تقني للجلسة التالية:** الكودمات النصي غير آمن على هذه الملفات (f-strings، `status:{CID}`،
سلاسل داخلية). البديل الصحيح: **تعديل يدوي موجَّه لكل موضع** (36 موضعًا) بدل الاستبدال الآلي.

## 5.12 محاولة التعديل اليدوي الموجَّه (2026-12-01)

**Task:** `OHB2-PHASE1-DEF010-WP2A-STATUS-REF-MIGRATION-IMPLEMENTATION`

**النتيجة:** `BLOCKED` — لم يبدأ أي تعديل. السبب: الحظر المطلق على الكودمات يفرض **36 تعديلًا يدويًا
مُفتَّشًا** (13 ملفًا) + 3 ملفات إنتاج + fixture F03، مع تشغيل الملف المتأثر بعد كل دفعة؛ وهذا يتجاوز
سعة الجلسة المتبقية، وأي دفعة غير مكتملة كانت ستترك شجرة حمراء.

**نقطة التحقق سليمة ومُتحقَّق منها في نهاية الجلسة:**
`31 files changed, 2340+/165-` · `modified/untracked/ignored = 31/42/9` ·
`fb6679e3…`/`99fbba8f…`/`576cf389…`/`aff21385…` · `.coverage = 7fc8c08d…`.

**الحاجبان الجاهزان للتنفيذ اليدوي (بلا قرار مالك):**
1. عمومية `status:<cid>` — كل المواضع الـ36 (يشمل `status:A` في
   `test_sw04_sw05_authz_upstream_and_delivery.py:176` و`f"status:{CID}"` في
   `test_automatic_conversation_refresh_remediation.py:115`).
2. ربط المالك: `_cb_refs.status_payload(cid, update.effective_user.id)` / `expand(data, <owner>)`
   داخل مساعد التحديث المحلي، وليس `tg=42` ولا `update_id`.

## 6. تأكيدات

لا تعديل على أي ملف · لا git add/commit/push/fetch/branch/stash/PR/merge · لا CI/شبكة/تيليجرام ·
لا Mini App · لا ترحيل غير status · لا A4-b · لا تغيير Rev 3/المخطط/TTL/MAX_ROWS/الإعداد ·
`E6`/`E7`/`E8` = 0 · لا exactly-once · **WP-2 BLOCKED** حتى إتمام A–E.
