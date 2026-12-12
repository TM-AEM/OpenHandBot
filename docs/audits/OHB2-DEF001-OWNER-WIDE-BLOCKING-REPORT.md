# OHB2-DEF001 — حجب النصّ على نطاق المالك بسبب `intent_recorded`

- **Task ID:** `OHB2-DEF001`
- **التاريخ:** 2026-12-12
- **الحالة:** `PARTIAL` (انظر §6). الفرع المحلي: `agent/ohb2-def001` على `8627c53511b272b02d48730a411f151019de4c28`. لا commit ولا push.

## 1. السبب الجذري (مُتحقَّق من الكود الفعلي)
`bot/handlers.py::handle_text` ⇒ `_handle_accompanying_text` ⇒ `Database.classify_attachment_routing(telegram_id, …)`
كان يستعلم `list_unresolved_attachment_batches(telegram_id)` بلا قيد `conversation_id`. أي دفعة `intent_recorded`
(لا منتج لانتقال بعدها؛ الـ reaper يتخطّاها) ⇒ `UNRESOLVED` ⇒ `rejected_ineligible` لكل نصّ لأي محادثة للمالك.
الارتباط بالمحادثة **موثوق** في المخطّط: `attachment_batches.conversation_id NOT NULL`، ودليل
`attachment_message_identity.conversation_id` يُكتب ذرّيًّا مع النيّة (`record_attachment_intent`).

## 2. التصحيح
- `Database.blocking_unresolved_attachment_batches(telegram_id, conversation_ids)` + معامل
  `target_conversation_ids` في `classify_attachment_routing`: `intent_recorded` تحجب **فقط** النصّ الموجَّه لمحادثتها.
- `handlers._text_target_conversation_ids`: المحادثات الموجودة التي قد تستلم النصّ (محادثة `reply` + `last_accessed`؛
  `newchat`/`reposearch` ⇒ لا شيء). مجموعة أوسع آمنة، بلا استنتاج من الأحدث/الطوابع.
- فحص ثانٍ عند الإرسال في `_send_prompt` على المحادثة الفعلية (يغلق سباق تغيّر الهدف بعد التصنيف).
- **fail-closed على نطاق المالك** عند: `conversation_id` فارغ، دليل هوية مفقود أو لمحادثة مختلفة، وحالتي
  `dispatching`/`uncertain` (نتيجة بعيدة مجهولة، بلا قرار مالك للتضييق).
- لا مخطّط جديد ولا ترحيل ولا تغيير بيانات. معامل `target_conversation_ids=None` يحفظ السلوك القديم.

## 3. السياسات المعتمدة
- **D-32** (نصّ القرار E.1): يحدّد الحالات الحاجبة ولا يحدّد نطاق المحادثة؛ النطاق على المالك كان تنفيذًا
  (docstring `list_unresolved_attachment_batches`) لا نصّ قرار. التفسير هنا **افتراض يحتاج تأكيد المالك**.
- **D-34 / N-2:** حجب الدفعات **النهائية** عبر المحادثات لم يُمسّ (التضييق يحتاج مقترحًا فنيًّا مراجَعًا وتصريحًا).
- **D-29:** الـ`pending` الحيّة عبر المحادثات لم تُمسّ. **OD-01/D-35:** لم تُمسّ.

## 4. الاسترداد (BLOCKED — قرار مالك)
إلغاء `intent_recorded` **غير منفَّذ**: قرار WP-01 Stage 1 اختار `pending` فقط؛ A2 (`+intent_recorded`) يحتاج
قاعدة واعية بدليل الهوية وقرارًا بشأن التخلّص من نيّة متينة (`OHB2-WP01-STAGE1-CANCELLATION-OWNER-DECISION-PACKAGE.md` §A)،
والانتقال لحالة نهائية يسمح للـ reaper بحذف البايتات (غير مصرّح). العزل بالمحادثة هو بديل الإصلاح الآمن.
الاختبارات تثبت أن `/attachments_cancel` و`/attachments_clear` ترفض `intent_recorded` (`not_eligible`) بلا تغيير.

## 5. الاختبارات
- جديد: `tests/test_ohb2_def001_conversation_scoped_unresolved.py` — 32 حالة (A لا يحجب B؛ A يحجب A؛ لا توجيه
  لمحادثة نشطة لاحقًا؛ تصنيف مستقل؛ ارتباط مفقود/متعارض/فارغ؛ ملكية؛ idempotency؛ تزامن بـ3 خيوط واتصالات
  منفصلة؛ rollback؛ فشل التصنيف/الفحص؛ الحالات الأخرى؛ تعطيل الاستقبال).
- تحقّق بالتخريب: تعطيل التضييق ⇒ 7 فشل؛ تعطيل فحص الإرسال ⇒ 1 فشل.
- معدَّل بمبرّر: إعادة تسمية `test_unresolved_…_other_conversation_still_blocks` (يمرّ لأن الدفعة بلا دليل هوية)،
  وإضافة الدالة الجديدة لـ stub قاعدة في `test_new03_unavailable_selection_atomicity.py`.
- النتائج (Python 3.13، محلي): baseline **4162 passed, 1 skipped**؛ بعد التعديل **4194 passed, 1 skipped, 0 failed**.
  `pyflakes` 0، `bandit -lll` = baseline (High severity 0)، `git diff --check` نظيف، `tools/check_quality_gates.py` OK.
- Node: `tests/frontend/` غير موجود في الـ checkout (خطوة CI أُزيلت مع Mini App) ⇒ 0 اختبار. لم يُشغَّل CI.

## 6. المتبقّي
1. **Notion «قائمة»: لم يُحدَّث** — موصّل Notion غير متصل بالجلسة.
2. إلغاء/حسم `intent_recorded`: قرار مالك (§4).
3. تأكيد المالك لتفسير D-32؛ تضييق `dispatching`/`uncertain` وN-2 للنهائي يحتاج قرارات منفصلة.
4. مراجعة مستقلة (E6) وقبول مالك (E7) لم يحدثا.

## 7. الملفات
`bot/db.py`, `bot/handlers.py`, `docs/OPERATIONS_RUNBOOK.md`, `.agent/PROGRESS.md`, هذا التقرير، واختبارات:
`test_ohb2_def001_conversation_scoped_unresolved.py` (جديد), `test_attachment_batch_state_routing_f1_1a.py`,
`test_new03_unavailable_selection_atomicity.py`.

---

## Update — OHB2-DEF001-FINAL (supersedes the "owner decision needed" items above)

Scoping now covers every state (pending, intent_recorded, dispatching, uncertain, expired, rejected, delivered, failed) and cancel is allowed for `intent_recorded` with an audit row. See `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md`. Evidence: full suite 4196 passed / 1 skipped; pyflakes 0; bandit severity-High 0; quality gates OK; doc-code parity 16 passed; mutation controls (scope→True: 14 fail; intent not cancellable: 4 fail; dispatching/uncertain cancellable: 2 fail; audit key changed: 3 fail).

---

## 8) التحقق المستقل — `OHB2-DEF001-FINAL-VERIFICATION` (2026-12-11)

**الحكم:** `PARTIAL`. معايير القبول 1–6 مُستوفاة بالأدلة أدناه؛ المعيار 7 (تحديث Notion «قائمة») غير مُستوفى لأن موصّل Notion غير متصل بالجلسة (لا أداة/توكن). CI: **NOT RUN** (لم يُصرَّح بـpush، ولم يُنفَّذ أي push/commit).

**خط الأساس (E0):** الفرع `main` عند `9c8b47569efac773bdcab4dccbf6baa332ee6cd9`، شجرة `f9b224b7de1e2714ead5c134f4f1a342b120fbf6`، شجرة عمل نظيفة، والفرع البعيد `origin/agent/ohb2-def001` على نفس الـcommit. لم يُعدَّل أي كود إنتاج: `git diff -- bot/ main.py automation/ tools/` فارغ بعد كل اختبار تخريب (تحقق SHA-256 للأصل: `bot/db.py` = `7b77868d9287…`، `bot/handlers.py` = `a393aebaacd4…`).

### 8.1 تدقيق المصدر (E0) — دورة حياة المرفقات

المسار الكامل: `handle_text` → `_handle_accompanying_text` (`bot/handlers.py:3359`) → `classify_attachment_routing` (`bot/db.py:3090`) → `_send_prompt` (`bot/handlers.py:3780`). المصادر الوحيدة للتصنيف/الحجب في الإنتاج:

- `classify_attachment_routing(... target_conversation_ids=_text_target_conversation_ids(db, telegram_id))` — لا يوجد أي استدعاء آخر له ولا فحص بديل على نطاق المالك (`grep` على `bot/`, `main.py`, `automation/`, `tools/`).
- `_send_prompt` يعيد الفحص على **المحادثة الفعلية** عبر `blocking_unresolved_attachment_batches(user, {conversation_id})`.
- `_text_target_conversation_ids` (`bot/handlers.py:3339`) = محادثة `reply` المعلّقة + `last_accessed`؛ فارغة لـ`newchat`/`reposearch`. لا استنتاج من الأحدث/الطوابع/النص.

الثوابت الثمانية (كلها مُتحقَّقة باختبار فعلي، لا بقراءة كود فقط):

| # | الثابت | الدليل |
| --- | --- | --- |
| 1 | دفعة A لا تحجب نصّ B | `test_unresolved_in_A_does_not_block_text_for_B`، `test_live_pending_in_A_does_not_block_text_for_B`، `test_terminal_in_A_does_not_block_text_for_B`، `test_every_state_is_scoped_by_conversation` (كل الحالات) |
| 2 | الاتجاه العكسي مطابق | `test_unresolved_in_B_does_not_block_text_for_A` + `test_every_state…` (db2 بمحادثة B) |
| 3 | نفس المحادثة تبقى آمنة | `test_unresolved_in_A_still_blocks_text_for_A`، `test_reply_kind_target_with_unresolved_is_blocked` |
| 4 | ارتباط مفقود/متعارض يفشل مغلقًا | `test_missing_identity_evidence_fails_closed_owner_wide`، `test_identity_pointing_to_other_conversation_fails_closed`، `test_blank_conversation_id_fails_closed`؛ `_unresolved_batch_blocks_targets` (`bot/db.py:2827`) |
| 5 | الهدف ثابت بين التصنيف والإرسال | `test_send_time_recheck_blocks_when_target_changed_after_classification`، `test_text_never_routed_to_later_active_conversation`؛ فحص `_send_prompt` |
| 6 | لا توجيه لمحادثة خاطئة | كل اختبارات المعالج تتحقق من `client.sends == [(CID, text)]` بالضبط |
| 7 | لا إعادة فتح/كتابة صامتة لحالة نهائية | `test_every_state…` (terminal)، اختبارات الـreaper، `cancelled` في `_NON_REAPABLE` (`bot/attachments.py:1357`) |
| 8 | لا حذف لأثر تدقيق/هوية | `test_intent_recorded_cancel_succeeds_with_audit_and_keeps_evidence`، `test_reaper_does_not_delete_intent_text_or_identity`؛ `DELETE FROM settings` في `bot/db.py` يخصّ `last_accessed` فقط (لا مفاتيح تدقيق) |

الحالات المؤكدة من المخطط: `pending`, `intent_recorded`, `dispatching`, `uncertain`, `expired`, `rejected`, `delivered`, `failed`, `cancelled`. `dispatching`/`uncertain`/`delivered`/`failed` بلا مُنتِج في الكود (Stage B) — سلوكها مُغطّى باختبارات قاعدة مباشرة فقط، كما هو موثّق.

### 8.2 اختبارات الإلغاء على مستوى المعالج (E3)

ملف جديد `tests/test_ohb2_def001_handler_cancel.py` — **18 اختبارًا** عبر `handlers.attachments_cancel` الحقيقي (PTB Update/Context، بلا شبكة): نجاح `intent_recorded` + أثر تدقيق `<owner>|<ts>|intent_recorded->cancelled` وحفظ النيّة/الهوية/البايتات؛ `pending` (regression)؛ الصيغة و`confirm` (5 أشكال، بما فيها `CoNfIrM`)؛ رفض مستخدم غير مصرّح بلا رد/تغيير؛ معرّف غير موجود؛ دفعة مالك آخر؛ دليل هوية متعارض (صفّان لمحادثتين) يبقى كما هو ويُلغى بالملكية+المعرّف؛ التكرار (`already_cancelled`) وثبات الأثر؛ نفس `update_id` (`duplicate`)؛ فشل قاعدة بعد كتابة التدقيق ⇒ rollback بلا رد نجاح؛ `dispatching`/`uncertain`/`expired` ⇒ `not_eligible`. الرسالة الناجحة لا تدّعي إلغاء رفع (`رفع`/`تم الإرسال`/`اتبعت` غير موجودة) لأن `intent_recorded` لم يُرسل بعيدًا.

### 8.3 اختبارات `AttachmentReaper` المستقلة (E3)

ملف جديد `tests/test_ohb2_def001_reaper.py` — **16 اختبارًا**: `intent_recorded`/`dispatching`/`uncertain` تُترك بايتاتها ودليلها (skipped، 0 حذف)؛ `cancelled` و`pending` الحيّة لا تُكنس؛ الحالات النهائية (`expired`/`rejected`/`delivered`/`failed`) تُكنس؛ `pending` المنتهية تُوسم `expired` وتُكنس؛ عزل المحادثات في الاتجاهين؛ idempotent/إعادة تشغيل؛ فشل FS يُرصد ويُعاد (DB-first: العنصر `reaped` والبايتات باقية)؛ فشل قاعدة ⇒ retry بلا حذف؛ سباق reaper×cancel (10 تكرارات): النهاية إمّا `cancelled` + أثر تدقيق + بايتات/عنصر محفوظ، وإمّا `expired` + عنصر `reaped` + بايتات محذوفة + بلا تدقيق، مع حفظ صفّ الهوية دائمًا — لا حالة مختلطة.

### 8.4 النتائج الكاملة (E1/E3/E4)

| الفحص | النتيجة الفعلية |
| --- | --- |
| اختبارات المعالج الجديدة (10 تشغيلات) | **18 passed** ×10، 0 فشل |
| اختبارات الـreaper الجديدة (10 تشغيلات) | **16 passed** ×10، 0 فشل |
| ملف DEF001 (بعد +3 اختبارات اتجاه) | **38 passed** |
| حزمة DEF001/الإلغاء/الـreaper ذات الصلة | **331 passed** (قبل الإضافات) |
| الحزمة الكاملة `python -m pytest -q` | **4234 passed, 0 failed, 0 skipped** في 354.78s |
| `pyflakes bot/ automation/ tools/ main.py tests/` | **0** |
| `bandit -r … -lll -s B613` | **No issues identified** (High=0) |
| `tools/check_quality_gates.py` | **OK** (exit 0) |
| `git diff --check` | نظيف |

ملاحظة على ادعاء سابق: «4196 passed, 1 skipped». الفارق = +34 اختبارًا جديدًا + 3 اتجاه + اختبار واحد كان يُتخطّى (`tests/test_reaper_thread_affinity.py::test_permission_error_is_retryable_and_keeps_db_on_loop`، `skipif os.geteuid()==0`) وعمل هنا لأن الجلسة بصلاحية `uid=10001` لا root. العدد الحالي 4234 بلا تخطٍّ.

### 8.5 اختبارات التخريب (mutation) — كلها مكتشفة ومُستعادة

| # | التخريب | النتيجة |
| --- | --- | --- |
| M1 | تعطيل تضييق `live`/`expired`/`terminal` (`_conversation_in_scope → True`) | **8 failed**, 30 passed |
| M8 | تعطيل تضييق `unresolved` (`return conversation_id in targets → True`) | **9 failed**, 29 passed |
| M2 | تعطيل فحص الإرسال في `_send_prompt` | **1 failed** |
| M3 | الإلغاء لـ`pending` فقط (إلغاء A2) | **5 failed**, 13 passed |
| M4 | تغيير مفتاح أثر التدقيق | **3 failed**, 15 passed |
| M5 | إضافة `intent_recorded` لمجموعة الكنس | **11 failed**, 5 passed |
| M6 | السماح بإلغاء `dispatching`/`uncertain` | **2 failed**, 16 passed |
| M7 | حذف فحص تطابق دليل الهوية (fail-closed) | **2 failed**, 33 passed |

بعد كل تخريب أُعيد الملف من نسخة أصلية وتحقّق SHA-256؛ لا فرق إنتاجي متبقٍ.

### 8.6 مراجعة قرارات المالك المعدَّلة

مقارنة `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md` بالأصل:

- **D-29** (`docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:1389`): الأصل **ينصّ صراحةً** على نطاق المالك (E.2 «سواء في نفس المحادثة أو عبر محادثات»، E.3 دفعة حيّة في محادثة أخرى). التعديل يوسمها **Superseded** بدقة. ✅
- **D-32** (`…:1544`): الأصل يحدّد **الحالات الحاجبة** فقط ولا يذكر نطاق المحادثة؛ عبارة التعديل «owner-wide scope was an implementation choice, not in D-32's text» **دقيقة**. ✅
- **D-34/N-2** (`…:1689`، البند E.10): الأصل **يُفصح** عن حجب نهائي عبر المحادثات كسلوك معروف ويشترط «مقترحًا تقنيًّا مراجَعًا وتصريحًا» لأي تضييق. التعديل يستبدله لمحادثة غير مرتبطة؛ الاستبدال واضح، لكن **سلطته** (نصّ تعليم المالك) غير موثّقة بمصدر داخل المستودع ⇒ **F-2**. ✅ للمحتوى، ⚠️ للسلطة.
- **WP-01 A1** (`docs/reviews/OHB2-WP01-STAGE1-CANCELLATION-OWNER-DECISION-PACKAGE.md:24,54`): A1 = `pending` فقط، A2 = `pending`+`intent_recorded`. التعديل يتبنّى A2 بدقة. ✅
- كل سلوك متغيّر له اختبار انحدار (الجدول §8.1 + §8.2/8.3). لا حذف لعنصر أمان/احتفاظ: التفويض للمالك فقط، `intent_text`/`attachment_message_identity`/البايتات/أثر التدقيق محفوظة.
- **لا** يوجد دليل داخل المستودع على موافقة مالك رسمية على التعديل؛ لم يُدَّعَ ذلك هنا.

### 8.7 الملاحظات المتبقية (لا تمنع الإغلاق الوظيفي)

- **F-1 (LOW — توثيق في الكود):** docstrings متقادمة: `list_unresolved_attachment_batches` و`blocking_unresolved_attachment_batches` (`bot/db.py:2782,2797`) ما زالت تصف حجبًا على نطاق المالك وتقول إن `dispatching`/`uncertain` تبقى على نطاق المالك، و`_handle_accompanying_text` (`bot/handlers.py:3359`) يصف multi-live/terminal على نطاق المالك — بينما الكود (والتعديل) يضيّقها لمحادثتها. **لا أثر سلوكي**؛ الاختبارات تثبّت السلوك. الإصلاح مهمة منفصلة.
- **F-2 (MEDIUM — مصدر السلطة):** سلطة التعديل (تعليم المالك) غير قابلة للتحقق من المستودع؛ لا يُدَّعى اعتماد رسمي.
- **F-3 (INFO):** `dispatching`/`uncertain` بلا مسار تعافٍ حتى Stage B؛ تحجب محادثتها فقط وتحفظ كل الأدلة.
- **F-4 (INFO):** الدفعات `cancelled` غير قابلة للكنس ⇒ بايتاتها تُحفظ دائمًا (احتفاظ بالأدلة، بلا سياسة تنظيف).
- **F-5 (INFO):** `delivered`/`failed` بلا مُنتِج في الكود؛ مُغطّاة باختبارات قاعدة مباشرة فقط.

### 8.8 Notion وCI

- **Notion «قائمة»: لم يُحدَّث** — لا أداة Notion ولا `NOTION_*` في البيئة ولا إعداد MCP؛ لم يُدَّعَ نجاح.
- **CI: NOT RUN** — يتطلب push إلى فرع بعيد، ولم يُصرَّح به؛ لم يُنفَّذ push/commit/merge/PR.

### 8.9 الملفات

معدَّل: `tests/test_ohb2_def001_conversation_scoped_unresolved.py` (+3 اختبارات اتجاه).
جديد: `tests/test_ohb2_def001_handler_cancel.py` (18)، `tests/test_ohb2_def001_reaper.py` (16).
توثيق: هذا التقرير، `.agent/PROGRESS.md`.
**لا تغيير في كود الإنتاج. لا commit/push.**

### 8.10 تصنيف الدليل وحدود الاستقلال (E6/E7)

- هذا التدقيق **تحقق مستقل بالمصدر والاختبارات (E0–E4)** أجرته جلسة منفصلة عن مؤلّف التنفيذ، لكنه **ليس E6** بالمعنى التعاقدي: أضاف اختبارات وحدّث تقارير (لم يبقَ read-only)، ولم يوجد مُراجع بهوية منفصلة.
- **E6 (مراجعة مستقلة): `INDEPENDENT_REVIEW_BLOCKED`** — لا مُراجع منفصل متاح؛ المطلوب مراجعة read-only لاختبارات هذا التدقيق نفسها.
- **E7 (قبول المالك): غير ممنوح** — لا يوجد سجل قبول صريح.
- **E5 (CI): `NOT RUN`** — لا push بدون تصريح. **E8 (نشر): غير مطبَّق**.

---

## 9. Post-audit hardening (OHB2-DEF001-POST-AUDIT-HARDENING)

This section records the follow-up to §8.6–§8.7. It does **not** reopen or weaken the
verified conversation-scoped isolation; it removes misleading documentation, replaces
ineffective assertions, makes the concurrency checks deterministic, exercises real
command dispatch, and closes the remaining acceptance race.

### 9.1 Findings addressed

| Finding | Action | Evidence |
| --- | --- | --- |
| F-1 (stale source docs) | Corrected the owner-wide wording in `bot/db.py` (`ATTACHMENT_BATCH_*` comment, `list_live_pending_attachment_batches`, `list_unresolved_attachment_batches`, `blocking_unresolved_attachment_batches`, `has_terminal_attachment_batch`, `classify_attachment_routing`) and `bot/handlers.py` (`_handle_accompanying_text` docstring + inline comment). | E0 source inspection; wording now matches the conversation-scoped code and D-34/OD-01 exceptions. |
| T-1 (dead assertion) | `assert ... if False else True` replaced by an exact check of the worker's actual classification (`NONE`/`CANCELLED`); added a deterministic unit-level negative control (`test_unrelated_conversation_is_none_with_unresolved_in_A`). | E3: mutation that disables unresolved scoping fails the new control (`UNRESOLVED != NONE`). |
| T-2 (silent skip) | `len(kw) == 2` replaced by explicit signature assertions (`chat_id`/`message_id` present and keyword-usable) and an unconditional call. | E3: renaming `message_id` fails the assertion (`must accept message_id`). |
| T-3 (handler called directly) | New `tests/test_ohb2_def001_command_dispatch.py` drives real `Application.process_update` command dispatch (BOT_COMMAND entity + registered handler): happy path, arg parsing, owner rejection, unknown batch, registration/callback identity. | E3: removing the `CommandHandler` registration fails 4 of 5 dispatch tests. |
| T-4 (probabilistic race) | The 10-iteration barrier race was replaced by two deterministic interleavings: cancel-wins (reaper paused before its CAS) and reaper-wins (cancel paused before its CAS), synchronized with events, no sleeps. | E3: both pass; unsafe CAS / expired-cancel mutations each fail the corresponding test. |
| F-5 (classify→acceptance race) | `add_or_group_outbox` accepts `block_on_attachment_state` and re-classifies the target conversation **inside the same `BEGIN IMMEDIATE`** transaction that writes the outbox row; a blocking state rolls back and raises `AttachmentStateChangedAtAcceptance`. `_send_prompt` converts it to `rejected_ineligible` + unresolved reply (no outbox row, no dispatch, no state consumed, batch untouched). | E3: 4 new interleaving tests; disabling the guard fails the two blocking tests and leaves the two non-blocking controls passing. |
| F-2 (provenance) | `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md` now has an explicit **Provenance** section: the instruction is recorded, no in-repo message/ticket/signature verifies it, and formal owner approval is **UNVERIFIED**. | E0. No fabricated reference; technical decision unchanged. |

### 9.2 F-5 behaviour

- **Early classification stays advisory.** `_handle_accompanying_text` still classifies
  before `_send_prompt`; its result is not treated as final.
- **Atomic acceptance.** The outbox transaction re-runs
  `classify_attachment_routing(target_conversation_ids={conversation_id})`. Because
  `accept_attachment_item_into_new_batch` and `cancel_pending_attachment_batch` also use
  `BEGIN IMMEDIATE`, a batch committed before acceptance is visible; a batch committed
  after acceptance cannot retroactively invalidate the queued prompt.
- **Refusal semantics.** Any state other than `NONE`/`CANCELLED` refuses:
  `live`, `expired_pending`, `unresolved`, `terminal_associated`, `terminal_unproven`,
  `multi_live`. `cancelled` is allowed (it does not block). The refusal is permanent
  (`rejected_ineligible`), replies with the existing unresolved message, writes no
  outbox row, and does not consume a one-shot reply state.
- **Scope.** Only the target conversation is re-classified; a batch in another
  conversation for the same owner does not block (covered by a dedicated test).

### 9.3 Verification (this task)

- Focused: `82 passed`, then `83 passed` after adding the deterministic T-1 control
  (`command_dispatch` 5, `f5_acceptance_race` 4, plus the updated DEF001/handler/reaper
  suites).
- Full suite: `4245 passed, 0 failed, 0 skipped` (350.35s).
- `python -m pyflakes bot/ automation/ tools/ main.py tests/` → 0.
- `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` → no issues
  identified (High 0).
- `python3 tools/check_quality_gates.py` → OK (G1–G7); `git diff --check` → clean.
- Mutation controls (temporary edits, restored and SHA-verified):
  - disable F-5 guard → 2 blocking tests fail, 2 non-blocking controls pass;
  - disable unresolved scoping → deterministic T-1 control fails;
  - rename `message_id` → T-2 assertion fails;
  - remove `attachments_cancel` registration → 4 dispatch tests fail;
  - unconditional reaper CAS → cancel-wins test fails (`expired != cancelled`);
  - allow cancelling expired → reaper-wins test fails (`cancelled != not_eligible`).

### 9.4 Remaining limits (unchanged, honest)

- **F-2:** formal owner approval remains **UNVERIFIED**; the document now says so.
- **E6 independent review:** `INDEPENDENT_REVIEW_BLOCKED` (no separate identity available).
- **E5 CI:** `NOT RUN` (no push/commit authorized in this task).
- **E7 owner acceptance:** not granted.
- **Notion:** not connected/updated.
- **Label note:** the `F-5` row in §9.1 is the classify→acceptance race found while
  hardening; §8.7's `F-5` (no producer for `delivered`/`failed`) is a separate INFO
  limitation and remains as stated.
- `dispatching`/`uncertain` still have no recovery path until Stage B; they block only
  their own conversation and preserve evidence.
- `delivered`/`failed` still have no producer in code; covered by direct-DB tests.
