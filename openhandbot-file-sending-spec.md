# خطة تنفيذ: إرسال الملفات والنص معًا من OpenHandBot إلى OpenHands

الأساس: `TM-AEM/OpenHandBot`، فرع `main`، commit `98b17f5`.
الحالة: تصميم فقط. لم يُنفَّذ شيء، ولم يُجرَّب رفع حقيقي على OpenHands.
قرارات المالك (2026-12-13): ق1–ق4 موافق، وق5: ملفات الكود تظل مرفوضة.
قبل التنفيذ: القرارات القديمة المانعة تُعالج ببرومت `openhandbot-file-sending-prompt.md`.

## 1. الخلاصة

ارفع كل ملف إلى sandbox المحادثة عبر **Agent Server**، ثم أرسل **رسالة واحدة** عبر الـ outbox الحالي فيها نص المستخدم + مسارات الملفات.

```
Telegram → staging المحلي (موجود)
        → outbox: قبل الإرسال: رفع الملفات (جديد)
        → send-message واحدة: النص + المسارات (موجود)
```

## 2. الوضع الحالي (من الكود)

- المستندات فقط، وبشرط `ATTACHMENT_DOCUMENT_INTAKE_ENABLED=1` (مقفول افتراضيًا). الصور وغيرها مرفوضة (`bot/app.py`).
- الملف يُحفظ في `attachment_staging/` ولا يُرسل أبدًا.
- الـ caption و`media_group_id` لا يُقرآن.
- النص بعد الملف يتسجل `intent_recorded` ولا شيء يرسله، ويحجب أي نص تالٍ للمحادثة حتى `/attachments_cancel <id> confirm`.
- Cloud V1 API ليس فيه رفع ملفات. الرفع على Agent Server:
  - `GET /api/v1/app-conversations?ids=` يرجّع `conversation_url` و`session_api_key`.
  - `POST {agent}/api/file/upload?path=<مسار مطلق>`، حقل multipart اسمه `file`، وهيدر `X-Session-API-Key`.
  - الرد فيه `file_size`. الكتابة تستبدل الملف، فإعادة الرفع لنفس المسار آمنة.

### ⚠️ فخ لازم يتصلّح

دفعة بحالة `delivered` أو `failed` تحجب **كل نص جديد** للمحادثة (`TERMINAL_UNPROVEN`، قاعدة D-34) ولا يمكن تبرئتها.
جرّبتها على قاعدة مؤقتة وتأكدت. لو أُضيف الإرسال بدون تعديلها، المحادثة تتقفل بعد أول ملف.

## 3. قرارات المالك

وثيقة `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md` تقول `BLOCKED`. القرارات المعتمدة لهذه الخطة:

- **ق1:** استخدام `session_api_key` (صلاحية كاملة على الـ sandbox) + اتصال ثانٍ بـ Agent Server.
  رأيي: مقبول، لأن البوت معه أصلًا Cloud API key، وهو أوسع ويجلب هذا المفتاح.
- **ق2:** قائمة نطاقات موثوقة من الإعدادات. لا يوجد التزام رسمي بثبات النطاق، فأي نطاق غير متوقع = رفض.
- **ق3:** `delivered` و`failed` لا تحجب النص الجديد. إعادة تسليم نفس رسالة تيليجرام تظل مرفوضة.
- **ق4:** السماح بإلغاء دفعة `uncertain` بتأكيد صريح، وإلا تحجب المحادثة للأبد.
- **ق5:** ملفات الكود (`py`, `js`, `sh`…) **تظل مرفوضة**.

هذه الخطة تغلق D-22 (ربط المرفقات بالـ outbox). ويجب تحديث وثائق D-05/D-06/D-16/D-34 بالقرارات.

## 4. المرحلة 0: تجربة حقيقية (قبل الكتابة)

بحساب المالك، من جهازه (Termux)، على محادثة اختبار جديدة، ولا تُلصق المفاتيح في أي شات أو commit:

```bash
curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" \
  "$OPENHANDS_BASE_URL/api/v1/app-conversations?ids=$CONVERSATION_ID"
# خذ conversation_url و session_api_key من الرد
AGENT="${CONVERSATION_URL%/api/conversations/*}"
curl -s -X POST -H "X-Session-API-Key: $SESSION_KEY" \
  -F "file=@test.txt" \
  "$AGENT/api/file/upload?path=/workspace/uploads/spike/test.txt"
```

ثم اطلب من الـ agent قراءة الملف. المطلوب إثباته:

1. شكل النطاق الفعلي (المثال الرسمي: `*.prod-runtime.all-hands.dev`).
2. أن `/workspace/uploads` قابل للكتابة والقراءة.
3. أن الملف يبقى بعد pause/resume.

**لو فشل أي بند: توقف وأبلغ المالك.**

## 5. التصميم

### 5.1 الإعدادات (`bot/config.py`، `.env.example`، README)

- `ATTACHMENT_REMOTE_DELIVERY_ENABLED=0`
- `OPENHANDS_AGENT_HOST_SUFFIXES=` (مثل `.prod-runtime.all-hands.dev`). فارغ = الإرسال مقفول.
- مقفول = السلوك الحالي بالضبط.

### 5.2 ملف جديد `bot/agent_files.py`

- `agent_base(conversation_url, suffixes) -> str`
  - `https` فقط، بدون userinfo، والـ hostname ينتهي بـ suffix يبدأ بنقطة.
  - القاعدة = ما قبل `/api/conversations/`.
- `upload_file(base, key, remote_path, name, data)`
  - `httpx.AsyncClient` **منفصل**: لا يحمل `Authorization` الخاص بالـ Cloud إطلاقًا.
  - `follow_redirects=False`، ومهلة 60 ثانية.
  - النجاح = 2xx و`file_size == len(data)`.
  - أخطاء مصنّفة: مؤقت / دائم / نطاق غير موثوق.
- `bot/openhands_client.py`: دالة `get_agent_access(conversation_id) -> (url, key)` من `get_conversations`.

### 5.3 التخزين (`bot/attachments.py`)

`StagingStore.read(token, expected_size) -> bytes`: ملف عادي داخل الجذر، بدون symlink (`O_NOFOLLOW`)، والحجم مطابق.

المسار البعيد يولّده الخادم:
`/workspace/uploads/{conversation_id}/{batch_id}/{NN}-{safe_name}`
(خارج أي git repo حتى لا يدخل في commit).

### 5.4 القاعدة (`bot/db.py`)

1. Migration:
   - `outbox.attachment_batch_id TEXT NULL` + فهرس unique جزئي.
   - `attachment_batches.caption_text TEXT NULL`.
2. `add_or_group_outbox(..., attachment_batch_id=None)`. عند تمريره، وفي نفس معاملة `BEGIN IMMEDIATE`:
   - CAS للدفعة من `pending` أو `intent_recorded` إلى `dispatching`.
   - تحقق: المالك، المحادثة، المهلة، عدم حذف المحادثة، وكل العناصر `stored`.
   - سجّل هوية الرسالة ونتيجة التحديث.
   - أدرج صفًا مستقلًا (بدون تجميع)، ولا تطبّق حارس المرفقات على دفعته نفسها.
   - انتبه: `update_id` لرسالة الملف يُسجَّل كمعالَج عند القبول، فلو مُرِّر هنا سترجع الدالة 0. في إرسال الـ caption والألبوم لا تمرّره؛ الـ CAS على الدفعة يمنع التكرار.
3. التجميع (بالوقت أو بالرد) يتجاهل الصفوف التي لها `attachment_batch_id`.
4. Trigger بنفس نمط `trg_outbox_review_update`:

```sql
CREATE TRIGGER IF NOT EXISTS trg_outbox_attachment_update
AFTER UPDATE OF status ON outbox
WHEN NEW.attachment_batch_id IS NOT NULL
BEGIN
  UPDATE attachment_batches SET
    status = CASE NEW.status
      WHEN 'sent' THEN 'delivered'
      WHEN 'unknown' THEN 'uncertain'
      WHEN 'failed' THEN 'failed'
      WHEN 'discarded' THEN 'failed'
      ELSE 'dispatching' END,
    updated_at = NEW.updated_at
  WHERE batch_id = NEW.attachment_batch_id
    AND status IN ('dispatching','uncertain');
END;
```

5. ق3: في `classify_attachment_routing` لا تحجب إلا `expired/rejected` غير المبرَّأة. فحص هوية الرسالة يبقى كما هو.
6. ق4: إلغاء `uncertain` يحوّلها `failed` (فيكنسها الـ reaper)، مع سجل تدقيق.

### 5.5 الإرسال (`bot/outbox.py::_deliver`)

بعد أن يصبح الـ sandbox `RUNNING` و**قبل** فحص الحذف وCAS `claimed→sending`:

```python
if item.attachment_batch_id:
    url, key = await client.get_agent_access(conversation_id)  # جديد بعد الـ resume
    base = agent_base(url, settings.agent_host_suffixes)
    for n, f in enumerate(db.batch_items(item.attachment_batch_id), 1):
        data = store.read(f.staging_token, f.size_bytes)
        await upload_file(base, key, remote_path(...), f.display_name, data)
```

- لا تغيّر `send_message` ولا سياسة at-most-once.
- تأكد أن رفعًا طويلًا لا يسمح لعامل آخر بأخذ نفس الصف.

| الفشل | التصرف |
|---|---|
| شبكة / مهلة / 5xx / 429 أثناء الرفع | `_retry_pre_cas` (آمن) |
| 401/403 | أعد جلب المفتاح في المحاولة التالية، ثم `failed` |
| 4xx آخر، نطاق غير موثوق، ملف مفقود | `failed` + رسالة للمستخدم |
| نتيجة `send-message` غامضة | `unknown` → `uncertain`، بدون إعادة إرسال |

### 5.6 تجربة المستخدم (`bot/handlers.py`)

| المستخدم يعمل | البوت يعمل |
|---|---|
| ملف + caption | يقبل ثم يرسل فورًا |
| ملفات ثم نص | النص يُرسل مع الدفعة (بدل `record_attachment_intent`) |
| ألبوم + caption | ينتظر ثانيتين هدوء ثم يرسل رسالة واحدة |
| ملف بدون نص | ينتظر النص 15 دقيقة، ولا يرسل بدونه |

- افحص الـ caption بـ `validate_accompanying_text`.
- الألبوم: ألغِ المؤقت **أول** ما يصل عنصر (قبل التنزيل)، وأعد تشغيله بعد القبول. خزّن `caption_text` بدون تغيير الحالة.
- لا إرسال مرفقات بدون نص مصاحب (شرط D-09-R1 رقم 5).
- لو فشل ملف من الألبوم: لا ترسل تلقائيًا، اعرض ما قُبل وزر «📤 إرسال» (`att:send:<batch_id>`) الذي يرسل مع الـ caption المحفوظ.
- بعد restart لا يوجد إرسال تلقائي للدفعات المعلّقة: يكتب المستخدم نصًا، أو يضغط الزر من `/attachments` لو فيه caption محفوظ.
- لو وصل نص أثناء مؤقت الألبوم: ألغِ المؤقت وأرسل الـ caption مع النص في رسالة واحدة.
- أثناء `dispatching` يُرفض النص التالي برسالة «انتظر» (السلوك الحالي).
- الدفعات القديمة `intent_recorded` لا تُرسل تلقائيًا: يلغيها المستخدم أو يرسلها بضغطة صريحة من `/attachments`.
- الزر يتحقق من المالك والمحادثة المختارة والمهلة.
- حدّث نصوص القبول والمساعدة.
- خارج النطاق: بدء محادثة **جديدة** بملفات (الـ sandbox لم يوجد بعد).

نص الرسالة:

```
<نص المستخدم>

Attached files (uploaded to the sandbox):
- /workspace/uploads/<conv>/<batch>/01-report.pdf
```

## 6. قواعد الأمان

- المفتاح في الذاكرة فقط: ليس في القاعدة ولا `outbox.error` ولا logs.
- لا تسجّل رد `app-conversations` كاملًا.
- اسم الملف لا يتحكم في المجلدات.
- لا ترسل رابط ملف Telegram إلى الـ agent (يحتوي توكن البوت).
- حد الحجم الحالي يبقى: 3 MiB للملف.

## 7. الاختبارات (`httpx.MockTransport`)

1. ملف + caption = رفع واحد ثم رسالة واحدة فيها النص والمسار.
2. ملف ثم نص = نفس النتيجة.
3. ألبوم 3 ملفات (مع تأخر عنصر) = رسالة واحدة بثلاثة مسارات.
4. 503 في الرفع: لا إرسال، ثم ينجح بنفس المسار.
5. 504 في الإرسال: `uncertain` بدون POST ثانٍ.
6. `http` أو نطاق غريب أو redirect: لا يخرج المفتاح.
7. `Authorization` لا يصل لـ Agent Server، والمفتاح ليس في القاعدة أو logs.
8. بعد `delivered` يُقبل النص التالي، وإعادة نفس الـ update لا تكرر شيئًا.
9. restart أثناء `claimed` و`sending`.
10. النص العادي لا يندمج مع صف المرفقات.
11. الميزة مقفولة = لا تغيير.

اختبارات D-34 الحالية ستفشل عمدًا بعد ق3 وتحتاج تحديثًا.

## 8. ترتيب التنفيذ وقواعد المستودع

1. المرحلة 0.
2. القاعدة + الإعدادات + الاختبارات.
3. `agent_files.py` + `_deliver`.
4. الـ handlers + README + وثائق القرارات.
5. لاحقًا: الصور (`filters.PHOTO`، أكبر `photo[-1]`). رؤية الـ agent للصورة تعتمد على موديل يدعم vision.

فرع `agent/send-files`، لا push على `main`، ولا PR إلا بطلب. شغّل `pytest` كاملًا و`tools/check_quality_gates.py`.

**القبول:** على الحساب الحقيقي، ترسل PDF مع caption، والـ agent يرد بمحتوى من داخله.

## 9. بديل لو رُفض ق1

ملفات النص فقط (`txt`, `md`, `json`, `csv`, `log`, `yaml`): فك UTF-8 بصرامة وضع المحتوى داخل نفس رسالة `send-message` (حد مقترح 64 KiB). بدون مفتاح جديد، لكن لا PDF ولا صور ولا ملفات ثنائية.

## 10. غير مُتحقَّق

- لا رفع ولا إرسال حقيقي.
- النطاق الفعلي، وصلاحيات `/workspace/uploads`، وبقاء الملفات.
- أن النسخة المنشورة من OpenHands Cloud تطابق الكود المقروء في 2026-12-13.

## مصادر

- https://docs.openhands.dev/cookbook/upload-skills
- `OpenHands/software-agent-sdk`: `openhands-agent-server/.../file_router.py`
- `OpenHands/enterprise`: `openhands/app_server/app_conversation/`
