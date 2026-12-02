# OHB2-PHASE1-DEF010-WP2-STATUS-COST-COPY-FULL-TXT-CALLBACK-MIGRATION (2026-12-01, re-attempt)

**Task ID:** `OHB2-PHASE1-DEF010-WP2-STATUS-COST-COPY-FULL-TXT-CALLBACK-MIGRATION`
**Verdict:** `BLOCKED` — **لم يُعدَّل أي ملف إنتاجي أو اختباري**. الحاجب ليس غموضًا تصميميًا بل **حجم
الترحيل المترابط** الذي يتجاوز ما يمكن تنفيذه والتحقق منه بأمان في جلسة واحدة دون ترك الشجرة حمراء.
هذا التكرار الثالث لنفس الحاجب ⇒ أُوقف المحاولة وفق §8 (Stuck protocol) وأُعيدت الحالة الأخيرة
الصالحة مع خيارات تنفيذ محدّدة.

> يُحدِّث هذا التقرير النسخة السابقة (BLOCKED، SHA-256 `808942f5…52baef`) بنفس الحكم وأدلة مقاسة
> أدقّ. **WP-1 = PARTIAL** (WP-1a أداة `issue_ref` متاحة ومُتحقَّقة؛ WP-1b ترحيل الـfixtures مؤجَّل).

لا تنفيذ · لا E6 · لا E7 · لا نشر.

---

## 1. الحالة قبل/بعد (بلا تغيير)

| البند | قبل | بعد |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | كما هو |
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 31 / 41 / 0 / 9 | **0 / 31 / 41 / 0 / 9** |
| `git diff --shortstat` | `2340+/165-` | **كما هو** |
| `.coverage` | `7fc8c08df561c7259c21acb692b1de4d9c9ebe88fdd734e1fcbf10b7f855977a` | بلا تغيير |

## 2. WP-2 المعتمد وخريطة الأفعال

§16.4: **WP-2** = `status`, `cost`, `copy`, `full`, `txt` (بلا معاملة) · ترتيب §6.2 · شرطها **WP-1**.

| الفعل | النطاق | حمولة الباني (`bot/keyboards.py`) | المعالج (`bot/handlers.py`) |
|---|---|---|---|
| `status` | `status` | `:254`, `:256` | `show_status:2043` |
| `cost` | `cost` | `:252` | `show_cost:2097` |
| `copy` | `copy` | `:238` | `copy_reply:1540` |
| `full` | `full` | `:240` | `full_reply:1597` |
| `txt` | `txt` | `:244` | `send_reply_txt:1746` |

الترتيب المُلزِم: `_allowed` → parse → resolve+consume → owner → scope →
`_authorized_conversation_status` → action.

## 3. لماذا الحجب الآن (أدلة مقاسة 2026-12-01)

### 3.1 ترابط لا يقبل التقسيم الجزئي

زر `status` يُبنى من `conversation_actions` التي تُستدعى في **6 مواضع إنتاجية**:
`bot/handlers.py:324, 1466, 1887, 2075, 2116` و`bot/refresh.py:356`. أي تحويل لعائلة واحدة يلمس كل
هذه المواضع (الزر يظهر في كل لوحة محادثة) — تغيير موزّع، لا «أصغر تغيير آمن».

### 3.2 حجم ترحيل الـfixtures (المحرّك الحقيقي للكتلة)

حمولات الأفعال الخمس في `tests/*.py`: **142 سطرًا مميزًا / 168 مطابقة بادئة** في 18 ملفًا، منها
**126 سطرًا يقود معالجًا** (26 توكيدًا فقط). توزيع الأسطر المُشغِّلة لكل فعل/ملف:

| الملف | status | cost | copy | full | txt | Σ |
|---|---|---|---|---|---|---|
| `tests/test_reply_txt_file_button.py` | 1 | – | 2 | 2 | 24 | 29 |
| `tests/test_stage4_f1_status_cost_operational_ack.py` | 13 | 9 | – | – | – | 22 |
| `tests/test_stage2_high_ack_blocking_fix.py` | – | – | 11 | 5 | – | 16 |
| `tests/test_wp03_handler_outcome_and_send_guards.py` | – | – | 3 | 2 | 6 | 11 |
| `tests/test_handlers.py` | 1 | 1 | 7 | 1 | – | 10 |
| `tests/test_manual_polling_handler_outcome_coverage.py` | 4 | 4 | – | – | 2 | 10 |
| `tests/test_plan05_status_cost_failure_visibility.py` | 4 | 4 | – | – | – | 8 |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | 3 | 3 | 1 | – | 1 | 8 |
| `tests/test_b06_file_routing.py` | 3 | 2 | 1 | 1 | – | 7 |
| `tests/test_automatic_prompt_routing.py` | 1 | – | 1 | 1 | 1 | 4 |
| `tests/test_f1_tombstone_enforcement.py` | 1 | 1 | 1 | 1 | – | 4 |
| `tests/test_sw07_api_handler_failure_propagation.py` | – | – | 2 | 2 | – | 4 |
| `tests/test_app.py` | – | 1 | 1 | 1 | – | 3 |
| `tests/test_f03_status_label_end_to_end.py` | 3 | – | – | – | – | 3 |
| `tests/test_keyboards.py` | 1 | 2 | – | – | – | 3 |
| `tests/test_features_hidden.py` | 1 | 1 | – | – | – | 2 |
| **Σ** | **36** | **28** | **30** | **16** | **34** | **144** |

(144 > 126 لأن السطر قد يحمل أكثر من بادئة؛ و168 = مجموع مطابقات كل بادئة على حِدة. الأرقام الثلاثة
متسقة ومفسَّرة.)

كل سطر يحتاج **رمزًا حقيقيًا من قاعدة الاختبار نفسه**: كل ملف يبني `Database` بطريقته ويستدعي المعالج
بدالة `_cb_update(...)` محلية ⇒ لا استبدال آلي أعمى، ولا رمز وهمي (§3.4 يمنع أي fallback، و«لا mocks»
شرط WP-1).

### 3.3 الباني بلا وصول لقاعدة البيانات

`conversation_actions(conversation_id, watched=False, *, has_reply=False, reply_cut=False,
mini_app_url="", files_cb=None)` — لا `db` ولا `telegram_id`. الإصدار داخل الباني يستلزم معامل
`refs` ⇒ **51 موضع استدعاء** (6 إنتاجية + **45 اختباريًا**).

### 3.4 لا يوجد ترتيب تنفيذ يبقي الشجرة خضراء

بعد ربط `status` فقط: كل `Q("status:c1")` غير المرحَّل يفشل (رمز مجهول)، وكل لوحة تُبنى بالباني
القديم تحمل معرّفًا خامًا ⇒ فشل اختبارات اللوحات. الربط والترحيل **لا ينفصلان**، وحجمهما معًا
(~144 موضعًا + 51 موضع استدعاء) يتجاوز جلسة تحقق واحدة بأمان.

## 4. الخيارات (قرار تخطيط مطلوب — لا قرار تصميم جديد)

| الخيار | الوصف | الأثر |
|---|---|---|
| **A (موصى به)** | تقسيم WP-2 إلى **5 مهام فرعية** (status → cost → copy → full → txt)، كل مهمة ترحّل fixtures فعلها + ربطه، مع إدخال بنية الإصدار المشتركة في المهمة الأولى | كل مهمة ≈ 3–12 ملفًا، قابلة للتحقق الكامل؛ 5 جلسات |
| **B** | جلسة واحدة كبيرة: ترحيل سكربتي لكل الـ144 موضعًا + 51 موضع استدعاء | فرق ضخم، مخاطر انحدار عالية، تحقق واحد في النهاية |
| **C** | إبقاء الباني كما هو وإدخال «ترميز عند نقطة إنهاء اللوحة» في المواضع الستة (انحراف عن §10.2 «producers = builders») | يقلّص إلى ~6 مواضع إنتاجية + الـfixtures، لكنه يحتاج تصديق تصميم |

**أصغر سؤال حاجب:** أيّ الخيارات الثلاثة يُعتمد لتنفيذ WP-2؟ (التوصية: **A**.)

## 5. تأكيدات

لا تعديل على أي ملف (الإنتاج/الاختبارات/التصميم/الإعداد) · لا git add/commit/push/fetch/branch/stash/
PR/merge · لا CI/شبكة/تيليجرام · لا Mini App · لا `open:`/`files`/`delete` · لا إزالة
`long_id_fallback_menu` · لا A4-b · لا تغيير `MAX_ROWS`/TTL/المخطط · `E6`/`E7`/`E8` = 0 ·
لا exactly-once.
