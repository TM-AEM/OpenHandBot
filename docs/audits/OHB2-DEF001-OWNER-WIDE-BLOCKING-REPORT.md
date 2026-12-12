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
